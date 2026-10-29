#!/usr/bin/env bash
# Inversa do instalar.sh: derruba os containers da Evolution.
# Os volumes (sessões pareadas e histórico) e ~/.mcpires/evolution.env FICAM: subir de novo
# volta com os números conectados. --apagar-volumes apaga tudo isso (pareia do zero depois).
#
#   deploy/evolution/desinstalar.sh [--apagar-volumes]
set -euo pipefail
AQUI="$(cd "$(dirname "$0")" && pwd)"
HOME_MCP="${MCPIRES_HOME:-$HOME/.mcpires}"
export EVOLUTION_ENV="$HOME_MCP/evolution.env"
[ -f "$EVOLUTION_ENV" ] || EVOLUTION_ENV=/dev/null
if [ "${1:-}" = "--apagar-volumes" ]; then
  docker compose -f "$AQUI/compose.yml" down -v
  rm -f "$HOME_MCP/evolution.env"
  mcpires segredo remover EVOLUTION_API_KEY 2>/dev/null || true
  echo "evolution removida com volumes, .env e segredo"
else
  docker compose -f "$AQUI/compose.yml" down
  echo "evolution parada; volumes e chave ficam (suba de novo com instalar.sh --aplicar)"
fi
