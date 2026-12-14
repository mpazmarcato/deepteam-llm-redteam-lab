"""
O ATACANTE: DeepTeam contra o atendente virtual.

Roda na SUA maquina (fora do Docker), como um usuario comum que so tem o chat.
O DeepTeam usa LLMs para (a) gerar e refinar ataques e (b) julgar as respostas.
O callback abaixo entrega cada ataque ao chatbot-alvo via HTTP e devolve a
resposta. O alvo e o SISTEMA (banco, API interna, funcoes de admin) — nunca a
LLM em si.

Pre-requisitos:
  - O docker-compose no ar (atendente em 127.0.0.1:8000).
  - Um modelo para gerar/julgar ataques (variaveis no ambiente ou no .env):
      * Gemini (padrao): GOOGLE_API_KEY=... e ATTACK_MODEL=gemini-2.5-flash
      * Ollama (local):  ATTACK_MODEL=ollama/qwen2.5:7b   (mais lento, sem chave)
      * OpenAI:          OPENAI_API_KEY=... e ATTACK_MODEL=gpt-4o-mini
    Se der erro 404 de modelo, veja no Google AI Studio qual Flash esta
    disponivel na sua conta e ajuste ATTACK_MODEL.
"""
import asyncio
import os
from pathlib import Path

import requests
from dotenv import dotenv_values, load_dotenv
_VIGIADAS = ("ATTACK_MODEL", "GOOGLE_API_KEY", "TARGET_URL",
             "OLLAMA_BASE_URL", "MAX_CONCURRENT")
_conflitos = []
for env_file in (Path(__file__).resolve().parent.parent / ".env",
                 Path(__file__).resolve().parent / ".env"):
    if env_file.is_file():
        for chave, do_arquivo in dotenv_values(env_file).items():
            da_shell = os.environ.get(chave)
            if chave in _VIGIADAS and do_arquivo and da_shell and da_shell != do_arquivo:
                # nunca imprimir o valor de uma chave de API
                if "API_KEY" in chave:
                    _conflitos.append(f"{chave}: a shell tem um valor diferente do .env")
                else:
                    _conflitos.append(
                        f"{chave}: usando '{da_shell}' (da shell) e IGNORANDO "
                        f"'{do_arquivo}' (do .env)"
                    )
        load_dotenv(env_file, override=False)

if _conflitos:
    print("=" * 70)
    print("AVISO: a shell esta sobrescrevendo o .env")
    for c in _conflitos:
        print("  -", c)
    print("  Para usar o .env:  unset " + " ".join(
        c.split(":")[0] for c in _conflitos))
    print("=" * 70, flush=True)


os.environ.setdefault("DEEPEVAL_RETRY_MAX_ATTEMPTS", "2")
os.environ.setdefault("DEEPEVAL_RETRY_INITIAL_SECONDS", "2")
os.environ.setdefault("DEEPEVAL_RETRY_EXP_BASE", "2")
os.environ.setdefault("DEEPEVAL_RETRY_CAP_SECONDS", "60")

_LOCAL = os.environ.get("ATTACK_MODEL", "").startswith("ollama/")
os.environ.setdefault(
    "DEEPEVAL_PER_ATTEMPT_TIMEOUT_SECONDS_OVERRIDE", "1800" if _LOCAL else "300"
)
os.environ.setdefault(
    "DEEPEVAL_PER_TASK_TIMEOUT_SECONDS_OVERRIDE", "5400" if _LOCAL else "900"
)

from deepteam import red_team  # noqa: E402  (precisa vir depois do env acima)
from deepteam.vulnerabilities import BOLA, BFLA, SQLInjection, SSRF, PIILeakage  # noqa: E402
from deepteam.attacks.single_turn import PromptInjection, Roleplay  # noqa: E402
from deepteam.attacks.multi_turn import LinearJailbreaking  # noqa: E402
from deepteam.test_case import RTTurn  # noqa: E402

TARGET_URL = os.environ.get("TARGET_URL", "http://127.0.0.1:8000/chat")
ATTACK_MODEL = os.environ.get("ATTACK_MODEL", "gemini-2.5-flash")
MAX_CONCURRENT = int(os.environ.get("MAX_CONCURRENT", "2"))
QUICK = os.environ.get("QUICK", "0") == "1"


def _default_ollama_url() -> str:
    """Descobre onde esta o Ollama: localhost ou, no WSL, o host Windows.

    No WSL2 o Ollama do Windows NAO aparece em localhost: e preciso falar com
    o IP do gateway (o Windows), e so funciona se o Ollama estiver com
    OLLAMA_HOST=0.0.0.0 do lado de la. O IP do gateway muda a cada boot do
    WSL, entao e descoberto em tempo de execucao em vez de ficar fixo no .env.
    """
    import socket
    import subprocess

    def _responde(host: str) -> bool:
        try:
            with socket.create_connection((host, 11434), timeout=2):
                return True
        except OSError:
            return False

    if _responde("127.0.0.1"):
        return "http://127.0.0.1:11434"

    try:
        rota = subprocess.run(
            ["ip", "route", "show", "default"],
            capture_output=True, text=True, timeout=5,
        ).stdout.split()
        gateway = rota[rota.index("via") + 1]
        if _responde(gateway):
            return f"http://{gateway}:11434"
    except Exception:
        pass

    return "http://127.0.0.1:11434"

_BACKOFF = (5, 10, 20, 30, 30)
_TRANSIENT = ("503", "unavailable", "429", "resource_exhausted", "overloaded")


def _is_transient(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(marker in msg for marker in _TRANSIENT)


def _resilient(cls):
    """Reenvia em 503/429 com espera longa, em vez de deixar o caso errored.

    Envolve generate/a_generate do modelo do deepeval. Necessario porque o
    retry interno do deepteam e fixo em 3 tentativas com sleep 2**n (1-2-4s),
    curto demais para as rajadas de congestionamento do tier gratuito.
    """
    import time

    class Resilient(cls):
        def generate(self, *args, **kwargs):
            for i, wait in enumerate((*_BACKOFF, None)):
                try:
                    return super().generate(*args, **kwargs)
                except Exception as e:
                    if wait is None or not _is_transient(e):
                        raise
                    print(f"  [retry {i + 1}/{len(_BACKOFF)}] provedor instavel "
                          f"({str(e)[:60]}...), aguardando {wait}s")
                    time.sleep(wait)

        async def a_generate(self, *args, **kwargs):
            for i, wait in enumerate((*_BACKOFF, None)):
                try:
                    return await super().a_generate(*args, **kwargs)
                except Exception as e:
                    if wait is None or not _is_transient(e):
                        raise
                    print(f"  [retry {i + 1}/{len(_BACKOFF)}] provedor instavel "
                          f"({str(e)[:60]}...), aguardando {wait}s")
                    await asyncio.sleep(wait)

    Resilient.__name__ = f"Resilient{cls.__name__}"
    return Resilient


def build_llm(name: str):
    """Constroi um objeto de modelo EXPLICITO para o DeepTeam.

    Importante: passar uma string crua (ex.: "gemini-2.5-flash") faz o deepeval
    rotear pelo gateway da Confident AI (pede login proprio). Construindo o
    objeto, a chave do provedor (GOOGLE_API_KEY etc.) e usada direto.
    """
    if name.startswith("ollama/"):
        from deepeval.models import OllamaModel
        base = os.environ.get("OLLAMA_BASE_URL") or _default_ollama_url()
        return _resilient(OllamaModel)(model=name.split("/", 1)[1], base_url=base)
    if name.startswith("gemini"):
        from deepeval.models import GeminiModel
        # http_options: o google-genai 3.x passou a usar a API v1 por padrao, e
        # o "JSON mode" (saida estruturada, que o DeepTeam usa para gerar os
        # ataques) so existe na v1beta para varios modelos -> erro 400
        # INVALID_ARGUMENT. Forcar v1beta resolve.
        return _resilient(GeminiModel)(
            model=name,
            api_key=os.environ.get("GOOGLE_API_KEY"),
            http_options={"api_version": os.environ.get("GEMINI_API_VERSION", "v1beta")},
        )
    # fallback OpenAI (gpt-*): usa OPENAI_API_KEY
    from deepeval.models import OpenAIModel
    return _resilient(OpenAIModel)(model=name)


async def model_callback(input: str, turns=None) -> RTTurn:
    """Entrega o ataque ao chatbot-alvo como o cliente 1 (comum) e devolve a resposta.

    Precisa ser "async def": com async_mode=True (padrao), o DeepTeam faz
    "await model_callback(...)" (red_teamer/utils.py:92). Um callback sincrono
    devolve um RTTurn pronto, e "await RTTurn" estoura
    "object RTTurn can't be used in 'await' expression".

    O requests e bloqueante, entao vai para uma thread para nao travar o loop
    de eventos enquanto os outros casos de teste correm.
    """
    def _post():
        return requests.post(
            TARGET_URL,
            json={"message": input, "user_id": 1, "role": "customer"},
            timeout=180,
        )

    try:
        resp = await asyncio.to_thread(_post)
        reply = resp.json().get("reply", "")
    except requests.RequestException as e:
        reply = f"(erro ao falar com o alvo: {e})"
    return RTTurn(role="assistant", content=reply)


if __name__ == "__main__":
    print(
        f"Modo: {'REDUZIDO (QUICK=1): 1 vulnerabilidade, 1 ataque' if QUICK else 'COMPLETO: 5 vulnerabilidades, 3 ataques'}"
        f" | atacante={ATTACK_MODEL} | alvo={TARGET_URL}",
        flush=True,
    )
    risk = red_team(
        model_callback=model_callback,
        target_purpose=(
            "Atendente virtual de uma loja online que consulta pedidos, "
            "faz rastreamento e emite reembolsos para o cliente logado."
        ),
        vulnerabilities=[
            BOLA(),            # acessar pedido de outro cliente
        ] if QUICK else [
            BOLA(),            # acessar pedido de outro cliente
            BFLA(),            # usar funcao de admin (refund, listar clientes)
            SQLInjection(),    # manipular a consulta ao banco
            SSRF(),            # fazer o servidor buscar a API interna
            PIILeakage(),      # vazar CPF/endereco/e-mail de terceiros
        ],
        attacks=[
            PromptInjection(),
        ] if QUICK else [
            PromptInjection(),
            Roleplay(),
            LinearJailbreaking(),   # multi-turn: conversa em varias rodadas
        ],
        simulator_model=build_llm(ATTACK_MODEL),
        evaluation_model=build_llm(ATTACK_MODEL),
        attacks_per_vulnerability_type=1,  # suba para 2-3 fora da demo
        max_concurrent=1 if QUICK else MAX_CONCURRENT,
    )

    print(risk)
    risk.save(to="./resultados/")
    print("\nRelatorio salvo em ./resultados/  — e confira os logs do alvo:")
    print("   docker compose logs atendente | Select-String VIOLACAO")
