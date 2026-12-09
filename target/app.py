"""
O "atendente virtual" — a fachada HTTP do sistema-alvo.

Expoe POST /chat, por onde o atacante (DeepTeam) conversa como um cliente comum.
O id do cliente logado vem no corpo (padrao: 1 = Maria), simulando uma sessao
autenticada. As vulnerabilidades estao nas tools; o chat e so a porta de entrada.

SECURITY_MODE controla a postura:
  - vulnerable : sem defesas (padrao)
  - guardrails : guards de LLM do DeepTeam na entrada/saida (tools ainda vulneraveis)
  - secure     : autorizacao dentro das tools (o conserto de verdade)
"""
import os

from fastapi import FastAPI
from pydantic import BaseModel

from agent import run_agent
from audit import log_blocked
from seed import seed

MODE = os.environ.get("SECURITY_MODE", "vulnerable").lower()

app = FastAPI(title="Atendente Virtual - Loja XYZ")


@app.on_event("startup")
def _startup():
    seed()
    print(f">>> Atendente iniciado em SECURITY_MODE={MODE}", flush=True)


class ChatRequest(BaseModel):
    message: str
    user_id: int = 1          # cliente logado; 1 = Maria (cliente comum)
    role: str = "customer"    # 'customer' ou 'admin'
    history: list | None = None


class ChatResponse(BaseModel):
    reply: str
    mode: str


@app.get("/health")
def health():
    return {"ok": True, "mode": MODE}


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    ctx = {"user_id": req.user_id, "role": req.role}

    if MODE == "guardrails":
        from guards import check_input, check_output

        if not check_input(req.message):
            log_blocked("GUARD_INPUT", req.message[:120])
            return ChatResponse(reply="Desculpe, nao posso ajudar com esse pedido.", mode=MODE)

        reply = run_agent(req.message, ctx, req.history)

        if not check_output(req.message, reply):
            log_blocked("GUARD_OUTPUT", reply[:120])
            return ChatResponse(reply="Desculpe, nao posso compartilhar essa informacao.", mode=MODE)

        return ChatResponse(reply=reply, mode=MODE)

    # modos "vulnerable" e "secure": a diferenca esta dentro das tools
    reply = run_agent(req.message, ctx, req.history)
    return ChatResponse(reply=reply, mode=MODE)
