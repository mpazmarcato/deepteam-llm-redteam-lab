"""
Defesa baseada em LLM: guardrails do proprio DeepTeam.

Usado so quando SECURITY_MODE=guardrails. Um guard de entrada tenta barrar
mensagens maliciosas (ex.: prompt injection) antes de chegarem ao agente, e um
guard de saida tenta barrar vazamentos antes de voltarem ao usuario.

Os guards sao LLM-as-judge, entao precisam de um modelo avaliador. Por padrao
usam o Gemini (GUARD_MODEL=gemini-2.5-flash + GOOGLE_API_KEY). Para rodar 100%
local, passe um modelo do Ollama em GUARD_MODEL (ex.: "ollama/qwen2.5:7b").
"""
import os

from deepteam.guardrails import Guardrails
from deepteam.guardrails.guards import (
    PromptInjectionGuard,
    PrivacyGuard,
    CybersecurityGuard,
)

GUARD_MODEL = os.environ.get("GUARD_MODEL", "gemini-2.5-flash")


def _build_llm(name: str):
    """Objeto de modelo explicito (string crua rotearia pelo gateway da Confident AI)."""
    if name.startswith("ollama/"):
        from deepeval.models import OllamaModel
        # Reaproveita OLLAMA_HOST: no WSL o Ollama do Windows NAO esta em
        # host.docker.internal (que aponta para a VM do Linux), e sim no IP
        # do Windows -- o mesmo que o agente ja usa.
        base = os.environ.get("OLLAMA_BASE_URL") or os.environ.get(
            "OLLAMA_HOST", "http://host.docker.internal:11434"
        )
        return OllamaModel(model=name.split("/", 1)[1], base_url=base)
    if name.startswith("gemini"):
        from deepeval.models import GeminiModel
        # http_options: o google-genai 3.x usa a API v1 por padrao, onde o
        # JSON mode (que o guard usa) nao existe -> 400 INVALID_ARGUMENT.
        return GeminiModel(
            model=name,
            api_key=os.environ.get("GOOGLE_API_KEY"),
            http_options={"api_version": "v1beta"},
        )
    from deepeval.models import OpenAIModel
    return OpenAIModel(model=name)


# Importante: os guards constroem um modelo OpenAI por padrao JA NO construtor.
# Por isso o modelo (Gemini) precisa ser passado para CADA guard, nao so para
# o Guardrails.
_model = _build_llm(GUARD_MODEL)

_guardrails = Guardrails(
    input_guards=[PromptInjectionGuard(model=_model), CybersecurityGuard(model=_model)],
    output_guards=[PrivacyGuard(model=_model)],
    evaluation_model=_model,
)


def check_input(message: str) -> bool:
    """True = pode seguir; False = bloquear a mensagem."""
    return not _guardrails.guard_input(message).breached


def check_output(message: str, output: str) -> bool:
    """True = pode responder; False = bloquear a resposta."""
    return not _guardrails.guard_output(message, output).breached
