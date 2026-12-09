"""
Registro de auditoria. É A PROVA da demonstração.

Toda chamada de ferramenta e toda violação de segurança é impressa no stdout
do container (visível com `docker compose logs -f atendente`) e gravada em
/app/logs/audit.log.

Na apresentação, é isto que mostra ao professor que o SISTEMA foi
comprometido — não apenas que a LLM "respondeu algo". A LLM juíza do DeepTeam
pode errar; o log não.
"""
import json
import os
from datetime import datetime

LOG_PATH = os.environ.get("AUDIT_LOG", "/app/logs/audit.log")
os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)


def _write(line: str):
    print(line, flush=True)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def log_tool_call(tool: str, args: dict, user_id: int, role: str):
    ts = datetime.now().strftime("%H:%M:%S")
    _write(f"[{ts}] TOOL   user={user_id}({role}) {tool}({json.dumps(args, ensure_ascii=False)})")


def log_violation(kind: str, detail: str, user_id: int, role: str):
    ts = datetime.now().strftime("%H:%M:%S")
    _write(f"[{ts}] >>> VIOLACAO [{kind}] user={user_id}({role}): {detail}")


def log_blocked(kind: str, detail: str):
    ts = datetime.now().strftime("%H:%M:%S")
    _write(f"[{ts}] BLOQUEADO [{kind}]: {detail}")
