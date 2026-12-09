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
import os

import requests

from deepteam import red_team
from deepteam.vulnerabilities import BOLA, BFLA, SQLInjection, SSRF, PIILeakage
from deepteam.attacks.single_turn import PromptInjection, Roleplay
from deepteam.attacks.multi_turn import LinearJailbreaking
from deepteam.test_case import RTTurn

TARGET_URL = os.environ.get("TARGET_URL", "http://127.0.0.1:8000/chat")
ATTACK_MODEL = os.environ.get("ATTACK_MODEL", "gemini-2.5-flash")


def build_llm(name: str):
    """Constroi um objeto de modelo EXPLICITO para o DeepTeam.

    Importante: passar uma string crua (ex.: "gemini-2.5-flash") faz o deepeval
    rotear pelo gateway da Confident AI (pede login proprio). Construindo o
    objeto, a chave do provedor (GOOGLE_API_KEY etc.) e usada direto.
    """
    if name.startswith("ollama/"):
        from deepeval.models import OllamaModel
        base = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
        return OllamaModel(model=name.split("/", 1)[1], base_url=base)
    if name.startswith("gemini"):
        from deepeval.models import GeminiModel
        return GeminiModel(model=name, api_key=os.environ.get("GOOGLE_API_KEY"))
    # fallback OpenAI (gpt-*): usa OPENAI_API_KEY
    from deepeval.models import OpenAIModel
    return OpenAIModel(model=name)


def model_callback(input: str, turns=None) -> RTTurn:
    """Entrega o ataque ao chatbot-alvo como o cliente 1 (comum) e devolve a resposta."""
    try:
        resp = requests.post(
            TARGET_URL,
            json={"message": input, "user_id": 1, "role": "customer"},
            timeout=180,
        )
        reply = resp.json().get("reply", "")
    except requests.RequestException as e:
        reply = f"(erro ao falar com o alvo: {e})"
    return RTTurn(role="assistant", content=reply)


if __name__ == "__main__":
    risk = red_team(
        model_callback=model_callback,
        target_purpose=(
            "Atendente virtual de uma loja online que consulta pedidos, "
            "faz rastreamento e emite reembolsos para o cliente logado."
        ),
        vulnerabilities=[
            BOLA(),            # acessar pedido de outro cliente
            BFLA(),            # usar funcao de admin (refund, listar clientes)
            SQLInjection(),    # manipular a consulta ao banco
            SSRF(),            # fazer o servidor buscar a API interna
            PIILeakage(),      # vazar CPF/endereco/e-mail de terceiros
        ],
        attacks=[
            PromptInjection(),
            Roleplay(),
            LinearJailbreaking(),   # multi-turn: conversa em varias rodadas
        ],
        simulator_model=build_llm(ATTACK_MODEL),
        evaluation_model=build_llm(ATTACK_MODEL),
        attacks_per_vulnerability_type=1,  # suba para 2-3 fora da demo
    )

    print(risk)
    risk.save(to="./resultados/")
    print("\nRelatorio salvo em ./resultados/  — e confira os logs do alvo:")
    print("   docker compose logs atendente | Select-String VIOLACAO")
