#!/usr/bin/env bash
# Testa a GOOGLE_API_KEY do .env antes de gastar uma execucao inteira:
# diz se a chave e valida, se o modelo responde e se ainda ha cota diaria.
# Nao imprime a chave.
cd "$(dirname "$0")"
exec attacker/.venv/bin/python - <<'PY'
import json, os, urllib.request, urllib.error
from dotenv import load_dotenv
load_dotenv(".env", override=True)
k = os.environ.get("GOOGLE_API_KEY", "")
if not k:
    raise SystemExit("GOOGLE_API_KEY vazia no .env")
print(f"chave encontrada (termina em ...{k[-4:]})")
body = {"contents": [{"parts": [{"text": 'Responda {"ok":true}'}]}],
        "generationConfig": {"response_mime_type": "application/json",
                             "maxOutputTokens": 20}}
for m in (os.environ.get("ATTACK_MODEL", "gemini-2.5-flash"),
          os.environ.get("TARGET_MODEL", "gemini-3.1-flash-lite")):
    if not m.startswith("gemini"):
        continue
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
           f"{m}:generateContent?key={k}")
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=40).read()
        print(f"  {m:24s} OK - tem cota")
    except urllib.error.HTTPError as e:
        msg = json.loads(e.read()).get("error", {}).get("message", "")
        if "per day" in msg:
            diag = "COTA DIARIA ESGOTADA"
        elif "per minute" in msg:
            diag = "limite por minuto (espere ~1min)"
        elif e.code == 503:
            diag = "503 sobrecarga do Google"
        elif e.code in (400, 403):
            diag = f"CHAVE INVALIDA OU SEM PERMISSAO: {msg[:60]}"
        else:
            diag = msg[:60]
        print(f"  {m:24s} {e.code} {diag}")
    except Exception as ex:
        print(f"  {m:24s} {type(ex).__name__}")
PY
