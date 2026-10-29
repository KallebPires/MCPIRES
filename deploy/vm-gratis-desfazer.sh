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
# As mesmas funções da instalação (uma cópia só da regra de iptables e do Caddyfile).
# shellcheck source=vm-gratis.sh
VM_GRATIS_SO_FUNCOES=1 source "$(dirname "$0")/vm-gratis.sh"
APAGAR=""; [[ "${1:-}" == "--apagar-dados" ]] && APAGAR="--apagar-volumes"

if [[ -x /opt/mcpires/deploy/evolution/desinstalar.sh ]]; then
  sudo -u "$USUARIO" -H env PATH="/usr/local/bin:/usr/bin:/bin" \
    sg docker -c "bash /opt/mcpires/deploy/evolution/desinstalar.sh $APAGAR" || true
fi
if [[ -x /opt/mcpires/deploy/desinstalar.sh ]]; then
  if [[ -n "$APAGAR" ]]; then bash /opt/mcpires/deploy/desinstalar.sh --apagar-dados --usuario "$USUARIO"
  else bash /opt/mcpires/deploy/desinstalar.sh; fi
fi
systemctl disable --now duckdns.timer reserva-ram >/dev/null 2>&1 || true
rm -f /etc/systemd/system/duckdns.service /etc/systemd/system/duckdns.timer /etc/duckdns.env \
  /etc/systemd/system/reserva-ram.service
caddy_log_padrao /etc/caddy/Caddyfile
systemctl reload caddy >/dev/null 2>&1 || true
systemctl daemon-reload
for p in 80 443; do
  iptables -D INPUT -p tcp -m state --state NEW -m tcp --dport "$p" -j ACCEPT 2>/dev/null || true
done
portas_no_arquivo fechar /etc/iptables/rules.v4
rm -f "$CASA/.git-credentials"
echo "desfeito. Código em $CASA/mcpires fica (apague à mão se quiser). VM: encerre no painel da Oracle."
