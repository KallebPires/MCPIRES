#!/usr/bin/env bash
# Confere, na VM, os critérios de "pronto" do mcpires na Oracle. Não muda nada, exceto um
# token temporário que ele mesmo cria e revoga para provar a autenticação de ponta a ponta.
#
#   sudo ~/mcpires/deploy/vm-gratis-conferir.sh
#
# Rode depois do vm-gratis.sh e de novo logo após um "sudo reboot" (aí ele também mede
# em quantos segundos depois do boot cada serviço subiu). Sai com o número de falhas.
# O que só dá para ver de fora ou no painel da Oracle sai no fim como lista manual.
set -uo pipefail
USUARIO="${MCPIRES_USUARIO:-${SUDO_USER:-ubuntu}}"
[[ $EUID -eq 0 ]] || { echo "rode com sudo" >&2; exit 1; }
CASA="$(getent passwd "$USUARIO" | cut -d: -f6)"
export MCPIRES_HOME="$CASA/.mcpires"
# shellcheck source=vm-gratis.sh
VM_GRATIS_SO_FUNCOES=1 source "$(dirname "$0")/vm-gratis.sh"
set +e  # o vm-gratis.sh liga o -e; aqui cada checagem conta e segue

FALHAS=0
ok() { echo "OK      $*"; }
ruim() { echo "FALHOU  $*"; FALHAS=$((FALHAS + 1)); }
info() { echo "INFO    $*"; }
# URL_CONF (com o token) passa por --preserve-env, não por argumento: argumento aparece no ps.
py() { sudo -u "$USUARIO" -H --preserve-env=URL_CONF env MCPIRES_HOME="$MCPIRES_HOME" /opt/mcpires/.venv/bin/python -c "$1"; }

DOMINIO="$(py 'from mcpires.config import carregar; print(carregar().dominio)')"
[[ -n "$DOMINIO" ]] || { echo "sem dominio em $MCPIRES_HOME/config.toml: rode o vm-gratis.sh antes" >&2; exit 1; }
BASE="https://$DOMINIO"
INICIO="$(date '+%Y-%m-%d %H:%M:%S')"

echo "== máquina"
META="$(curl -s -m 3 -H 'Authorization: Bearer Oracle' http://169.254.169.254/opc/v2/instance/ || true)"
if [[ -n "$META" ]]; then
  read -r SHAPE OCPU MEM REGIAO < <(python3 -c 'import sys,json; d=json.load(sys.stdin); c=d.get("shapeConfig",{})
print(d.get("shape"), c.get("ocpus"), c.get("memoryInGBs"), d.get("canonicalRegionName") or d.get("region"))' <<<"$META")
  [[ "$SHAPE" == VM.Standard.A1.Flex ]] && ok "shape $SHAPE" || ruim "shape $SHAPE (esperado VM.Standard.A1.Flex)"
  python3 -c "import sys; sys.exit(0 if float('$OCPU') <= 2 and float('$MEM') <= 12 else 1)" \
    && ok "$OCPU OCPU / $MEM GB (limite Always Free: 2 / 12 no total)" \
    || ruim "$OCPU OCPU / $MEM GB passa do Always Free (2 / 12): a Oracle desliga e apaga as A1"
  info "região $REGIAO (precisa ser a home region; o selo Always Free se vê no painel)"
else
  info "metadados da Oracle inacessíveis: não é uma VM da Oracle? shape não conferido"
fi

echo "== serviços (ativos agora e ligados no boot)"
for s in mcpires caddy docker duckdns.timer reserva-ram; do
  if [[ "$s" == reserva-ram ]] && ! systemctl cat reserva-ram >/dev/null 2>&1; then info "reserva-ram desligada (RESERVA_RAM_MB=0)"; continue; fi
  if systemctl is-active -q "$s" && systemctl is-enabled -q "$s"; then ok "$s ativo e no boot"; else ruim "$s ativo e no boot"; fi
done
EVO="$(docker inspect -f '{{.State.Running}} {{.HostConfig.RestartPolicy.Name}}' mcpires-evolution-evolution-1 2>/dev/null)"
[[ "$EVO" == "true unless-stopped" ]] && ok "Evolution rodando e volta no boot" || ruim "Evolution rodando e volta no boot ($EVO)"

echo "== HTTPS e autenticação ($BASE)"
codigo() { curl -s -m 15 -o /dev/null -w '%{http_code}' "$@"; }
# Mesmo motivo: a URL com token entra pelo stdin do curl (-K -), não pela linha de comando.
codigo_secreto() { printf 'url = "%s"\n' "$1" | curl -s -m 15 -o /dev/null -w '%{http_code}' -X POST -K -; }
[[ "$(codigo "$BASE/healthz")" == 200 ]] && ok "/healthz 200" || ruim "/healthz não respondeu 200"
[[ "$(codigo -X POST "$BASE/mcp")" == 401 ]] && ok "/mcp sem token: 401" || ruim "/mcp sem token não deu 401"
FALSO="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
[[ "$(codigo_secreto "$BASE/mcp/$FALSO/")" == 401 ]] && ok "token errado: 401" || ruim "token errado não deu 401"

NOME="conferir-$(date +%s)"
TOKEN="$(py "from mcpires.acesso import Tokens; from mcpires.config import carregar; print(Tokens(carregar().tokens).criar('$NOME'))")"
if [[ -z "$TOKEN" ]]; then
  ruim "não consegui criar o token temporário"
else
  # O token vai por variável de ambiente, nunca por argumento (argumento aparece no ps).
  export URL_CONF="$BASE/mcp/$TOKEN/"
  N="$(py 'import asyncio, os
from mcp import Client
async def m():
    async with Client(os.environ["URL_CONF"]) as c:
        print(len((await c.list_tools()).tools))
asyncio.run(m())' 2>/dev/null | tail -1)"
  unset URL_CONF
  [[ "$N" =~ ^[0-9]+$ && "$N" -gt 0 ]] && ok "token válido: cliente MCP conectou e listou $N ferramentas" \
    || ruim "token válido: cliente MCP não conectou"
  sudo -u "$USUARIO" -H env MCPIRES_HOME="$MCPIRES_HOME" mcpires token revogar "$NOME" >/dev/null
  [[ "$(codigo_secreto "$BASE/mcp/$TOKEN/")" == 401 ]] && ok "token revogado: 401" || ruim "token revogado não deu 401"
  sleep 2
  vazou=0
  journalctl -u mcpires -u caddy --since "$INICIO" --no-pager 2>/dev/null | grep -qFf <(printf "%s\n" "$TOKEN") && vazou=1
  grep -rqFf <(printf "%s\n" "$TOKEN") /var/log/caddy "$MCPIRES_HOME/auditoria.jsonl" 2>/dev/null && vazou=1
  [[ $vazou -eq 0 ]] && ok "token não aparece no journal (mcpires, caddy), em /var/log/caddy nem na auditoria" \
    || ruim "o token APARECEU num log: revogue os tokens e veja o Caddyfile"
  unset TOKEN
fi

echo "== portas"
EXPOSTAS="$(ss -tlnH | portas_expostas)"
[[ -z "$EXPOSTAS" ]] && ok "fora do 127.0.0.1 só 22/80/443" || ruim "escutando fora do 127.0.0.1: $(echo "$EXPOSTAS" | tr '\n' ' ')"
iptables -C INPUT -p tcp -m state --state NEW -m tcp --dport 443 -j ACCEPT 2>/dev/null \
  && ok "iptables libera 443" || ruim "iptables não libera 443"

echo "== memória (a Oracle recolhe se CPU, rede e memória ficarem < 20%)"
USO="$(awk '/^MemTotal:/{t=$2} /^MemAvailable:/{a=$2} END{printf "%d", (t-a)*100/t}' /proc/meminfo)"
[[ "$USO" -ge 25 ]] && ok "memória em uso: ${USO}% (>= 25%)" || ruim "memória em uso: ${USO}% (< 25%: aumente RESERVA_RAM_MB)"
systemctl list-units --all --no-legend 2>/dev/null | grep -q 'oracle-cloud-agent' \
  && info "Oracle Cloud Agent presente: confira no painel o plugin Compute Instance Monitoring ligado" \
  || info "Oracle Cloud Agent não achado: sem ele o painel não mostra Memory Utilization"

echo "== boot"
UPTIME="$(cut -d. -f1 /proc/uptime)"
if [[ "$UPTIME" -lt 1800 ]]; then
  for s in mcpires caddy; do
    t="$(systemctl show "$s" -p ActiveEnterTimestampMonotonic --value)"
    seg=$(( t / 1000000 ))
    [[ "$t" -gt 0 && "$seg" -le 120 ]] && ok "$s subiu ${seg}s depois do boot (<= 120)" \
      || ruim "$s subiu ${seg}s depois do boot (> 120 ou não subiu)"
  done
else
  info "boot há $((UPTIME / 60)) min: para medir a volta, rode sudo reboot e este script de novo em até 30 min"
fi

cat <<MANUAL

== confira à mão (fora da VM ou no painel)
  [ ] celular no 4G: $BASE/healthz responde
  [ ] de outra máquina: nmap -Pn -p 1-65535 $DOMINIO  -> só 22, 80 e 443 abertas
  [ ] painel: shape com selo "Always Free-eligible", home region, nenhum recurso sem o selo
  [ ] painel: nunca clicar em Upgrade / Pay As You Go; Budget com alerta a partir de R\$ 1
  [ ] após 48 h: Memory Utilization estável > 25% e Cost Analysis em R\$ 0

$FALHAS falha(s).
MANUAL
exit "$FALHAS"
