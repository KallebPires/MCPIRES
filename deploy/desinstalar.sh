#!/usr/bin/env bash
# Desfaz o instalar.sh: para os serviços (mcpires, lastro, túnel), tira o bloco
# do Caddy e apaga /opt/mcpires.
# Os dados (~/.mcpires: cofre, tokens, auditoria, backups) ficam, a não ser
# que você passe --apagar-dados --usuario EU.
#
#   sudo ./deploy/desinstalar.sh [--apagar-dados --usuario EU]
set -euo pipefail

APAGAR_DADOS=0
USUARIO="${SUDO_USER:-}"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --apagar-dados) APAGAR_DADOS=1; shift ;;
    --usuario) USUARIO="$2"; shift 2 ;;
    -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
    *) echo "opção desconhecida: $1" >&2; exit 2 ;;
  esac
done
[[ $EUID -eq 0 ]] || { echo "rode com sudo" >&2; exit 1; }

echo "==> serviços"
for unit in mcpires mcpires-lastro; do
  systemctl disable --now "$unit" 2>/dev/null || true
  rm -f "/etc/systemd/system/$unit.service"
done
systemctl daemon-reload

echo "==> Cloudflare Tunnel"
# só mexe no cloudflared se foi o instalar.sh que o instalou
if [[ -f /etc/mcpires-instalou-cloudflared ]]; then
  cloudflared service uninstall >/dev/null 2>&1 || true
  apt-get remove -y -qq cloudflared >/dev/null 2>&1 || true
  rm -f /etc/apt/sources.list.d/cloudflared.list /usr/share/keyrings/cloudflare-main.gpg
  rm -f /etc/mcpires-instalou-cloudflared
fi

echo "==> Caddy"
rm -f /etc/caddy/sites/mcpires.caddy
if [[ -f /etc/caddy/Caddyfile ]]; then
  # tira só a linha que o instalar.sh pôs, e só se não sobrou outro site em sites/
  if ! ls /etc/caddy/sites/*.caddy >/dev/null 2>&1; then
    sed -i '/import sites\/\*\.caddy  # mcpires/d' /etc/caddy/Caddyfile
  fi
  systemctl reload caddy 2>/dev/null || true
fi

if [[ -f /etc/mcpires-instalou-terraform ]]; then
  echo "==> Terraform"
  apt-get remove -y -qq terraform >/dev/null 2>&1 || true
  rm -f /etc/apt/sources.list.d/hashicorp.list /usr/share/keyrings/hashicorp.gpg /etc/mcpires-instalou-terraform
fi

echo "==> código"
rm -f /usr/local/bin/mcpires
rm -rf /opt/mcpires

if [[ $APAGAR_DADOS -eq 1 ]]; then
  [[ -n "$USUARIO" ]] || { echo "informe --usuario para apagar os dados" >&2; exit 1; }
  CASA="$(getent passwd "$USUARIO" | cut -d: -f6)"
  echo "==> apagando $CASA/.mcpires (cofre, tokens, auditoria, backups)"
  rm -rf "$CASA/.mcpires"
else
  echo "dados mantidos em ~/.mcpires (use --apagar-dados para remover)"
fi
echo "desinstalado."
