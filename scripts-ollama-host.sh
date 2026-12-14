#!/usr/bin/env bash
# Atualiza OLLAMA_HOST no .env com o IP atual do Windows visto pelo WSL.
# Necessario porque esse IP muda a cada boot do WSL, e o container precisa
# dele para falar com o Ollama que roda no Windows (host.docker.internal
# aponta para a VM do WSL, nao para o Windows).
set -euo pipefail
cd "$(dirname "$0")"
IP=$(ip route show default | awk '{print $3}')
if ! timeout 3 bash -c "</dev/tcp/$IP/11434" 2>/dev/null; then
  echo "Ollama nao responde em $IP:11434."
  echo "No Windows: setx OLLAMA_HOST 0.0.0.0 e reinicie o Ollama."
  exit 1
fi
sed -i "s|^OLLAMA_HOST=.*|OLLAMA_HOST=http://$IP:11434|" .env
echo "OLLAMA_HOST=http://$IP:11434 gravado no .env"
echo "Agora: docker compose up -d atendente"
