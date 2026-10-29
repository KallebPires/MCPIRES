#!/usr/bin/env bash
# Sobe a Evolution API (compose.yml ao lado) e grava a chave no cofre do mcpires.
# Rode como o MESMO usuário do serviço mcpires (não root; precisa de docker sem sudo).
#
#   deploy/evolution/instalar.sh            # seco: só valida o compose
#   deploy/evolution/instalar.sh --aplicar  # sobe db + evolution em 127.0.0.1:${EVOLUTION_PORTA:-8080}
#
# A chave e a senha do banco são geradas uma vez e ficam em ~/.mcpires/evolution.env (0600);
# a chave vai também para o cofre (EVOLUTION_API_KEY), por stdin, nunca na tela.
# Inversa: deploy/evolution/desinstalar.sh
set -euo pipefail
AQUI="$(cd "$(dirname "$0")" && pwd)"
COMPOSE="$AQUI/compose.yml"
HOME_MCP="${MCPIRES_HOME:-$HOME/.mcpires}"
ENVF="$HOME_MCP/evolution.env"
PORTA="${EVOLUTION_PORTA:-8080}"
falha() { echo "ERRO: $*" >&2; exit 1; }

command -v docker >/dev/null || falha "docker não instalado"
if [ "${1:-}" != "--aplicar" ]; then
  EVOLUTION_ENV=/dev/null docker compose -f "$COMPOSE" config -q && echo "compose válido. SECO: nada alterado. Para subir: $0 --aplicar"
  exit 0
fi
command -v mcpires >/dev/null || falha "mcpires fora do PATH (rode deploy/instalar.sh antes)"
umask 077
mkdir -p "$HOME_MCP"
if [ ! -s "$ENVF" ]; then
  K="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
  P="$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"
  printf 'AUTHENTICATION_API_KEY=%s\nPOSTGRES_PASSWORD=%s\nDATABASE_CONNECTION_URI=postgresql://evo:%s@db:5432/evo?schema=public\n' \
    "$K" "$P" "$P" > "$ENVF.novo"
  mv "$ENVF.novo" "$ENVF"
  echo "chave e senha geradas em $ENVF (0600)"
fi
chmod 600 "$ENVF"
K="$(sed -n 's/^AUTHENTICATION_API_KEY=//p' "$ENVF")"
[ -n "$K" ] || falha "AUTHENTICATION_API_KEY vazia em $ENVF"
# gravar recusa se já existe; trocar mantém o cofre igual ao .env se alguém regenerou.
if mcpires segredo listar | grep -qx EVOLUTION_API_KEY; then
  printf %s "$K" | mcpires segredo trocar EVOLUTION_API_KEY >/dev/null
else
  printf %s "$K" | mcpires segredo gravar EVOLUTION_API_KEY >/dev/null
fi
echo "EVOLUTION_API_KEY no cofre (${#K} caracteres)"

export EVOLUTION_ENV="$ENVF" EVOLUTION_PORTA="$PORTA"
docker compose -f "$COMPOSE" up -d --wait --wait-timeout 180 db
docker compose -f "$COMPOSE" up -d evolution
for _ in $(seq 1 60); do
  # "Enviado" não é "entregue": só declara no ar se a API autenticada responde.
  if [ "$(curl -s -m 3 -o /dev/null -w '%{http_code}' -H "apikey: $K" "http://127.0.0.1:$PORTA/instance/fetchInstances" || true)" = 200 ]; then
    echo "evolution no ar em 127.0.0.1:$PORTA"
    echo "próximo: em ~/.mcpires/config.toml, [whatsapp] url = \"http://127.0.0.1:$PORTA\" e instancia = \"<nome>\";"
    echo "         reinicie o mcpires e chame whatsapp_instancias acao='criar' + whatsapp_conectar."
    exit 0
  fi
  sleep 2
done
falha "evolution não respondeu em 127.0.0.1:$PORTA (docker compose -p mcpires-evolution logs evolution)"
