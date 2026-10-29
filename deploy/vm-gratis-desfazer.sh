#!/usr/bin/env bash
# Inversa do vm-gratis.sh: tira Evolution, mcpires/Caddy, DuckDNS, regras de firewall e o
# token de leitura do GitHub. Os dados (~/.mcpires, volumes da Evolution) FICAM, para dar
# para levantar de novo com os números pareados; --apagar-dados apaga também.
#
#   sudo deploy/vm-gratis-desfazer.sh [--apagar-dados]
set -euo pipefail
USUARIO="${MCPIRES_USUARIO:-${SUDO_USER:-ubuntu}}"
[[ $EUID -eq 0 ]] || { echo "rode com sudo" >&2; exit 1; }
CASA="$(getent passwd "$USUARIO" | cut -d: -f6)"
APAGAR=""; [[ "${1:-}" == "--apagar-dados" ]] && APAGAR="--apagar-volumes"

if [[ -x /opt/mcpires/deploy/evolution/desinstalar.sh ]]; then
  sudo -u "$USUARIO" -H env PATH="/usr/local/bin:/usr/bin:/bin" \
    sg docker -c "bash /opt/mcpires/deploy/evolution/desinstalar.sh $APAGAR" || true
fi
if [[ -x /opt/mcpires/deploy/desinstalar.sh ]]; then
  if [[ -n "$APAGAR" ]]; then bash /opt/mcpires/deploy/desinstalar.sh --apagar-dados --usuario "$USUARIO"
  else bash /opt/mcpires/deploy/desinstalar.sh; fi
fi
systemctl disable --now duckdns.timer >/dev/null 2>&1 || true
rm -f /etc/systemd/system/duckdns.service /etc/systemd/system/duckdns.timer /etc/duckdns.env
systemctl daemon-reload
for p in 80 443; do
  iptables -D INPUT -p tcp --dport "$p" -m state --state NEW -j ACCEPT 2>/dev/null || true
done
command -v netfilter-persistent >/dev/null && netfilter-persistent save >/dev/null 2>&1 || true
rm -f "$CASA/.git-credentials"
echo "desfeito. Código em $CASA/mcpires fica (apague à mão se quiser). VM: encerre no painel da Oracle."
