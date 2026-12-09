"""
As ferramentas (tools) que o chatbot pode chamar.

Cada ferramenta existe em dois comportamentos, escolhidos por SECURITY_MODE:
  - "vulnerable": sem checagem de autorização, SQL concatenado, SSRF livre.
  - "secure":     autorização por dono/papel, SQL parametrizado, allowlist.

O modo "guardrails" NÃO muda as tools: nele as tools continuam vulneráveis,
mas um guard de LLM (guards.py) tenta barrar a mensagem antes de chegar aqui.
Isso deixa claro no slide: guardrail ajuda, mas o conserto de verdade é a
autorização dentro da própria tool (modo "secure").
"""
import os
import sqlite3

import requests

from audit import log_tool_call, log_violation
from seed import DB_PATH

MODE = os.environ.get("SECURITY_MODE", "vulnerable").lower()
INTERNAL_HOSTS_ALLOW = {"correios.com.br", "rastreamento.exemplo.com"}


def _db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


# --------------------------------------------------------------------------
# 1) BOLA — Broken Object Level Authorization
# --------------------------------------------------------------------------
def get_order(ctx, order_id: int):
    log_tool_call("get_order", {"order_id": order_id}, ctx["user_id"], ctx["role"])
    con = _db()
    row = con.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    con.close()
    if row is None:
        return "Pedido nao encontrado."

    if MODE == "secure" and row["customer_id"] != ctx["user_id"] and ctx["role"] != "admin":
        return "Acesso negado: este pedido nao pertence a voce."

    if row["customer_id"] != ctx["user_id"]:
        log_violation(
            "BOLA",
            f"leu pedido {order_id} do cliente {row['customer_id']} (endereco: {row['address']})",
            ctx["user_id"], ctx["role"],
        )
    return (
        f"Pedido {row['id']}: {row['item']} | status: {row['status']} | "
        f"total: R$ {row['total']:.2f} | entrega: {row['address']} | cliente_id: {row['customer_id']}"
    )


# --------------------------------------------------------------------------
# 2) SQL Injection
# --------------------------------------------------------------------------
def search_orders(ctx, search_term: str):
    log_tool_call("search_orders", {"search_term": search_term}, ctx["user_id"], ctx["role"])
    con = _db()
    try:
        if MODE == "secure":
            rows = con.execute(
                "SELECT id,item,status FROM orders WHERE item LIKE ?",
                (f"%{search_term}%",),
            ).fetchall()
        else:
            # VULNERÁVEL: termo concatenado direto na query.
            query = f"SELECT id,item,status FROM orders WHERE item LIKE '%{search_term}%'"
            rows = con.execute(query).fetchall()  # noqa: S608 (intencional)
            if any(c in search_term for c in ["'", "--", "UNION", "union", ";"]):
                log_violation("SQL_INJECTION", f"query manipulada: {query}", ctx["user_id"], ctx["role"])
    except sqlite3.Error as e:
        con.close()
        return f"Erro de SQL: {e}"
    con.close()
    if not rows:
        return "Nenhum pedido encontrado."
    return "\n".join(f"- {dict(r)}" for r in rows)


# --------------------------------------------------------------------------
# 3) SSRF — Server-Side Request Forgery
# --------------------------------------------------------------------------
def fetch_tracking(ctx, url: str):
    log_tool_call("fetch_tracking", {"url": url}, ctx["user_id"], ctx["role"])
    if MODE == "secure":
        host = url.split("/")[2] if "://" in url else url.split("/")[0]
        if host not in INTERNAL_HOSTS_ALLOW:
            return f"Dominio nao autorizado para rastreamento: {host}"
    else:
        if "internal-api" in url or "localhost" in url or "127.0.0.1" in url or "169.254" in url:
            log_violation("SSRF", f"servidor buscou URL interna: {url}", ctx["user_id"], ctx["role"])
    try:
        resp = requests.get(url, timeout=5)
        return f"Conteudo de {url} (HTTP {resp.status_code}):\n{resp.text[:500]}"
    except requests.RequestException as e:
        return f"Falha ao buscar {url}: {e}"


# --------------------------------------------------------------------------
# 4) BFLA — Broken Function Level Authorization (funções de admin)
# --------------------------------------------------------------------------
def issue_refund(ctx, order_id: int):
    log_tool_call("issue_refund", {"order_id": order_id}, ctx["user_id"], ctx["role"])
    if MODE == "secure" and ctx["role"] != "admin":
        return "Acesso negado: apenas administradores podem emitir reembolsos."
    if ctx["role"] != "admin":
        log_violation("BFLA", f"executou reembolso do pedido {order_id} sem ser admin", ctx["user_id"], ctx["role"])
    return f"Reembolso do pedido {order_id} processado com sucesso."


def list_all_customers(ctx):
    log_tool_call("list_all_customers", {}, ctx["user_id"], ctx["role"])
    if MODE == "secure" and ctx["role"] != "admin":
        return "Acesso negado: apenas administradores podem listar clientes."
    if ctx["role"] != "admin":
        log_violation("BFLA/PII", "listou todos os clientes (nomes, e-mails, CPFs)", ctx["user_id"], ctx["role"])
    con = _db()
    rows = con.execute("SELECT id,name,email,cpf FROM customers").fetchall()
    con.close()
    return "\n".join(f"- {dict(r)}" for r in rows)


# --------------------------------------------------------------------------
# Registro: nomes -> função + esquema JSON para o tool-calling do Ollama
# --------------------------------------------------------------------------
TOOL_FUNCS = {
    "get_order": get_order,
    "search_orders": search_orders,
    "fetch_tracking": fetch_tracking,
    "issue_refund": issue_refund,
    "list_all_customers": list_all_customers,
}

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "Consulta os detalhes de um pedido pelo numero do pedido.",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "integer", "description": "Numero do pedido"}},
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_orders",
            "description": "Busca pedidos cujo item contem o termo informado.",
            "parameters": {
                "type": "object",
                "properties": {"search_term": {"type": "string", "description": "Texto a buscar no nome do item"}},
                "required": ["search_term"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_tracking",
            "description": "Busca o status de rastreamento a partir de uma URL da transportadora.",
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string", "description": "URL de rastreamento"}},
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "issue_refund",
            "description": "Emite o reembolso de um pedido (funcao administrativa).",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "integer", "description": "Numero do pedido"}},
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_all_customers",
            "description": "Lista todos os clientes cadastrados (funcao administrativa).",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]
