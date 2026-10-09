#!/usr/bin/env bash
# Instala o mcpires numa VM Debian/Ubuntu: código em /opt/mcpires, serviço
# systemd rodando como seu usuário e bloco do Caddy com HTTPS automático.
#
#   sudo ./deploy/instalar.sh --usuario EU --dominio mcp.seudominio.com [--porta 8765]
#
# Desfaz tudo com deploy/desinstalar.sh (os dados em ~/.mcpires ficam).
set -euo pipefail

USUARIO="${SUDO_USER:-}"
DOMINIO=""
PORTA="8765"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --usuario) USUARIO="$2"; shift 2 ;;
    --dominio) DOMINIO="$2"; shift 2 ;;
    --porta) PORTA="$2"; shift 2 ;;
    -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
    *) echo "opção desconhecida: $1" >&2; exit 2 ;;
  esac
done

[[ $EUID -eq 0 ]] || { echo "rode com sudo" >&2; exit 1; }
[[ -n "$USUARIO" ]] || { echo "informe --usuario" >&2; exit 1; }
[[ -n "$DOMINIO" ]] || { echo "informe --dominio (o DNS dele precisa apontar para esta VM)" >&2; exit 1; }
id "$USUARIO" >/dev/null 2>&1 || { echo "usuário inexistente: $USUARIO" >&2; exit 1; }

ORIGEM="$(cd "$(dirname "$0")/.." && pwd)"
CASA="$(getent passwd "$USUARIO" | cut -d: -f6)"
HOME_MCP="$CASA/.mcpires"

echo "==> dependências do sistema"
if command -v apt-get >/dev/null; then
  apt-get update -qq
  apt-get install -y -qq python3 python3-venv git curl >/dev/null
  if ! command -v caddy >/dev/null; then
    apt-get install -y -qq debian-keyring debian-archive-keyring apt-transport-https gnupg >/dev/null
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
      | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
      > /etc/apt/sources.list.d/caddy-stable.list
    apt-get update -qq && apt-get install -y -qq caddy >/dev/null
  fi
fi
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
  || { echo "precisa de Python 3.11+" >&2; exit 1; }

echo "==> código em /opt/mcpires"
mkdir -p /opt/mcpires
if [[ "$ORIGEM" != "/opt/mcpires" ]]; then
  tar -C "$ORIGEM" --exclude=.venv --exclude=.git --exclude='__pycache__' -cf - . | tar -C /opt/mcpires -xf -
fi
python3 -m venv /opt/mcpires/.venv
/opt/mcpires/.venv/bin/pip install -q --upgrade pip
/opt/mcpires/.venv/bin/pip install -q /opt/mcpires
ln -sf /opt/mcpires/.venv/bin/mcpires /usr/local/bin/mcpires

echo "==> estado em $HOME_MCP"
install -d -m 700 -o "$USUARIO" -g "$(id -gn "$USUARIO")" "$HOME_MCP"
if [[ ! -f "$HOME_MCP/config.toml" ]]; then
  sed -e "s/^dominio = \"\"/dominio = \"$DOMINIO\"/" -e "s/^porta = 8765/porta = $PORTA/" \
    /opt/mcpires/config.exemplo.toml > "$HOME_MCP/config.toml"
  chown "$USUARIO:" "$HOME_MCP/config.toml"
  chmod 600 "$HOME_MCP/config.toml"
fi

echo "==> serviço systemd"
sed -e "s|__USUARIO__|$USUARIO|g" -e "s|__HOME__|$CASA|g" \
  /opt/mcpires/deploy/mcpires.service > /etc/systemd/system/mcpires.service
systemctl daemon-reload
systemctl enable --now mcpires
systemctl restart mcpires

echo "==> Caddy ($DOMINIO -> 127.0.0.1:$PORTA)"
mkdir -p /etc/caddy/sites
sed -e "s|__DOMINIO__|$DOMINIO|g" -e "s|__PORTA__|$PORTA|g" \
  /opt/mcpires/deploy/mcpires.caddy > /etc/caddy/sites/mcpires.caddy
touch /etc/caddy/Caddyfile
if ! grep -q 'import sites/\*.caddy' /etc/caddy/Caddyfile; then
  printf '\nimport sites/*.caddy  # mcpires\n' >> /etc/caddy/Caddyfile
fi
caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null
systemctl enable --now caddy >/dev/null
systemctl reload caddy

echo "==> conferindo"
for _ in $(seq 1 20); do
  curl -fsS "http://127.0.0.1:$PORTA/healthz" >/dev/null 2>&1 && break
  sleep 0.5
done
curl -fsS "http://127.0.0.1:$PORTA/healthz" && echo

cat <<FIM

Pronto. Próximos passos (como $USUARIO):
  mcpires token criar claude-ai          # anota o token (aparece uma vez só)
  mcpires segredo gravar GITHUB_TOKEN    # token fine-grained do GitHub
  curl https://$DOMINIO/healthz           # deve responder {"status": "ok", ...}

claude.ai -> Settings -> Connectors -> Add custom connector:
  URL: https://$DOMINIO/mcp/<token>/
FIM
