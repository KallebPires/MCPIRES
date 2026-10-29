#!/usr/bin/env bash
# Levanta o mcpires inteiro numa VM Ubuntu vazia (feito para a Oracle Cloud Always Free ARM,
# 2 CPU / 12 GB, custo R$0): Docker, Node + navegador da fábrica, mcpires + Caddy (HTTPS),
# Evolution (WhatsApp) e DuckDNS (domínio grátis que acompanha o IP).
#
# Uso (na VM, uma vez; rodar de novo é seguro: cada passo confere antes de fazer):
#   export DUCKDNS_SUBDOMINIO=meumcp DUCKDNS_TOKEN=... GITHUB_TOKEN_LEITURA=...
#   curl -fsSL -H "Authorization: Bearer $GITHUB_TOKEN_LEITURA" \
#     https://raw.githubusercontent.com/KallebPires/MCPIRES/main/deploy/vm-gratis.sh | sudo -E bash
#
#   --seco   mostra o plano e confere as variáveis, sem mudar nada
#
# Inversa: deploy/vm-gratis-desfazer.sh. A inversa da VM em si é encerrá-la no painel da
# Oracle; levantar de novo é rodar este script numa VM nova (a Oracle recupera VM ociosa,
# por isso este script existe).
set -euo pipefail

USUARIO="${MCPIRES_USUARIO:-${SUDO_USER:-ubuntu}}"
REPO="${MCPIRES_REPO:-KallebPires/MCPIRES}"
SUB="${DUCKDNS_SUBDOMINIO:-}"
INSTANCIA="${WHATSAPP_INSTANCIA:-kalleb}"
# ~30% de 12 GB. Se o uso normal (Docker + Evolution + Chromium) já passar de 30% com
# folga, dá para baixar: RESERVA_RAM_MB=2000. 0 desliga a reserva.
RESERVA_MB="${RESERVA_RAM_MB:-3500}"
SECO=0; [[ "${1:-}" == "--seco" ]] && SECO=1

falha() { echo "ERRO: $*" >&2; exit 1; }
passo() { echo; echo "==> $*"; }

# ---- Funções puras (arquivo/entrada -> saída). A inversa e os testes as carregam com
# VM_GRATIS_SO_FUNCOES=1 source vm-gratis.sh, sem rodar a instalação: uma cópia só da
# regra, senão instalar e desfazer divergem.
LINHA_PORTA='-A INPUT -p tcp -m state --state NEW -m tcp --dport %s -j ACCEPT'

portas_no_arquivo() {  # abrir|fechar ARQUIVO_RULES_V4 -- só linhas do INPUT, nunca chains do Docker
  local acao="$1" arq="$2" p linha
  [[ -f "$arq" ]] || return 0
  for p in 80 443; do
    # shellcheck disable=SC2059
    linha="$(printf -- "$LINHA_PORTA" "$p")"
    if [[ "$acao" == abrir ]]; then
      grep -qxF -- "$linha" "$arq" && continue
      # Antes do primeiro REJECT do INPUT: depois dele a regra nunca seria alcançada.
      awk -v l="$linha" '!f && /^-A INPUT -j REJECT/ {print l; f=1} {print}' "$arq" > "$arq.novo"
      grep -qxF -- "$linha" "$arq.novo" || { rm -f "$arq.novo"; echo "sem REJECT no INPUT de $arq" >&2; return 1; }
      mv "$arq.novo" "$arq"
    else
      grep -vxF -- "$linha" "$arq" > "$arq.novo" || true
      mv "$arq.novo" "$arq"
    fi
  done
}

caddy_log_sem_uri() {  # ARQUIVO_CADDYFILE: põe no topo o bloco global que cala o log de erro
  local arq="$1"
  grep -q 'exclude http.log.error' "$arq" && return 0
  # Opções globais têm de ser o primeiro e único bloco "{": se já existe um, não dá para empilhar.
  if grep -qE '^[[:space:]]*\{[[:space:]]*$' "$arq"; then
    echo "$arq já tem bloco global: ponha nele  log default { exclude http.log.error http.handlers.reverse_proxy }" >&2
    return 1
  fi
  { printf '{\n\tlog default {\n\t\texclude http.log.error http.handlers.reverse_proxy\n\t}\n}\n\n'; cat "$arq"; } > "$arq.novo"
  mv "$arq.novo" "$arq"
}

caddy_log_padrao() {  # inversa de caddy_log_sem_uri: tira só o bloco que ela pôs
  local arq="$1"
  [[ -f "$arq" ]] && grep -q 'exclude http.log.error' "$arq" || return 0
  awk 'NR==1 && $0=="{" {pulando=1} pulando {if ($0=="}") {pulando=0; vazio=1}; next}
       vazio && $0=="" {vazio=0; next} {vazio=0; print}' "$arq" > "$arq.novo"
  mv "$arq.novo" "$arq"
}

portas_expostas() {  # stdin: saída do "ss -tlnH"; imprime o que escuta fora do loopback além de 22/80/443
  awk '{print $4}' | grep -vE '^(127\.|\[::1\])' | grep -vE ':(22|80|443)$' || true
}

[[ "${VM_GRATIS_SO_FUNCOES:-}" == 1 ]] && return 0

[[ -n "$SUB" ]] || falha "defina DUCKDNS_SUBDOMINIO (só o nome, sem .duckdns.org)"
[[ "$SUB" =~ ^[a-z0-9-]{1,63}$ ]] || falha "DUCKDNS_SUBDOMINIO inválido: use só letras minúsculas, números e -"
[[ -n "${DUCKDNS_TOKEN:-}" ]] || falha "defina DUCKDNS_TOKEN (duckdns.org, depois de entrar, no topo da página)"
[[ -n "${GITHUB_TOKEN_LEITURA:-}" ]] || falha "defina GITHUB_TOKEN_LEITURA (token fine-grained só com Contents: Read no $REPO)"
[[ "$RESERVA_MB" =~ ^[0-9]+$ ]] || falha "RESERVA_RAM_MB deve ser um número em MB (0 desliga)"
DOMINIO="$SUB.duckdns.org"

if [[ $SECO -eq 1 ]]; then
  cat <<PLANO
SECO: nada alterado. Faria, na ordem:
  1. firewall local: libera 80 e 443 antes do REJECT (em memória e em /etc/iptables/rules.v4,
     só linhas do INPUT; nada de netfilter-persistent save, que gravaria as chains do Docker)
  2. DuckDNS: $DOMINIO aponta para este IP, conferido a cada 5 min (timer systemd)
  3. Docker + compose; Node 22; stress-ng; unattended-upgrades
  4. código de $REPO em /home/$USUARIO/mcpires (token só de leitura, guardado 0600)
  5. deploy/instalar.sh: mcpires em /opt/mcpires, serviço, Caddy com HTTPS em $DOMINIO;
     log de acesso descartado e log de erro do Caddy sem URI (token pode estar no caminho)
  6. fábrica: npm ci + Chromium (ferramentas fabrica e navegar)
  7. Evolution (WhatsApp) em 127.0.0.1:8080, instância padrão "$INSTANCIA"
  8. reserva-ram: ${RESERVA_MB} MB parados (0 = sem reserva), quase sem CPU
  9. confere https://$DOMINIO/healthz e que nada além de 22/80/443 escuta fora do 127.0.0.1
Lembrete: no painel da Oracle, a Security List da VCN precisa liberar TCP 80 e 443 (entrada).
PLANO
  exit 0
fi

[[ $EUID -eq 0 ]] || falha "rode com sudo -E (o -E leva as variáveis)"
id "$USUARIO" >/dev/null 2>&1 || falha "usuário inexistente: $USUARIO (defina MCPIRES_USUARIO)"
CASA="$(getent passwd "$USUARIO" | cut -d: -f6)"
comousuario() { sudo -u "$USUARIO" -H env PATH="/usr/local/bin:/usr/bin:/bin" "$@"; }

passo "firewall local (80/443)"
# A imagem Ubuntu da Oracle traz um REJECT no fim do INPUT; sem estas regras o Caddy
# não emite o certificado (desafio na 80) e ninguém chega na 443, mesmo com a VCN aberta.
# Roda ANTES do Docker. A regra entra em memória antes do REJECT (não no fim, onde nunca
# seria alcançada) e é persistida editando só as linhas do INPUT em rules.v4: um
# "netfilter-persistent save" gravaria também as chains do Docker, que no boot seguinte
# voltariam antes do próprio Docker e quebrariam a rede dos containers.
for p in 80 443; do
  if ! iptables -C INPUT -p tcp -m state --state NEW -m tcp --dport "$p" -j ACCEPT 2>/dev/null; then
    n="$(iptables -L INPUT --line-numbers -n | awk '$2 == "REJECT" {print $1; exit}')"
    if [[ -n "$n" ]]; then iptables -I INPUT "$n" -p tcp -m state --state NEW -m tcp --dport "$p" -j ACCEPT
    else iptables -A INPUT -p tcp -m state --state NEW -m tcp --dport "$p" -j ACCEPT; fi
  fi
done
portas_no_arquivo abrir /etc/iptables/rules.v4 || falha "abra 80/443 à mão em /etc/iptables/rules.v4"

passo "DuckDNS ($DOMINIO)"
install -m 600 /dev/null /etc/duckdns.env
printf 'DUCKDNS_SUBDOMINIO=%s\nDUCKDNS_TOKEN=%s\n' "$SUB" "$DUCKDNS_TOKEN" > /etc/duckdns.env
cat > /etc/systemd/system/duckdns.service <<'UNIT'
[Unit]
Description=DuckDNS: aponta o subdomínio para o IP atual desta VM (inversa: vm-gratis-desfazer.sh)
After=network-online.target
[Service]
Type=oneshot
EnvironmentFile=/etc/duckdns.env
# "OK" no corpo é a única prova de que atualizou; KO = token ou subdomínio errado.
ExecStart=/bin/sh -c 'r=$(curl -fsS "https://www.duckdns.org/update?domains=$DUCKDNS_SUBDOMINIO&token=$DUCKDNS_TOKEN&ip=") && [ "$r" = OK ]'
UNIT
cat > /etc/systemd/system/duckdns.timer <<'UNIT'
[Unit]
Description=DuckDNS a cada 5 min
[Timer]
OnBootSec=30s
OnUnitActiveSec=5min
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl start duckdns.service || falha "DuckDNS respondeu KO: confira DUCKDNS_TOKEN e DUCKDNS_SUBDOMINIO"
systemctl enable --now duckdns.timer >/dev/null
echo "DuckDNS OK"

passo "Docker e Node 22"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq ca-certificates curl git python3 python3-venv stress-ng unattended-upgrades docker.io >/dev/null
apt-get install -y -qq docker-compose-v2 >/dev/null 2>&1 || apt-get install -y -qq docker-compose-plugin >/dev/null
systemctl enable --now docker >/dev/null
usermod -aG docker "$USUARIO"
if ! node -v 2>/dev/null | grep -q '^v2[2-9]'; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | bash - >/dev/null
  apt-get install -y -qq nodejs >/dev/null
fi
docker compose version >/dev/null || falha "docker compose ausente"

passo "código ($REPO)"
CODIGO="$CASA/mcpires"
# O token entra pelo credential store (0600) e não fica na URL do remote: git remote -v
# e qualquer log de comando mostrariam a URL inteira.
comousuario git config --global credential.helper store
install -m 600 -o "$USUARIO" -g "$(id -gn "$USUARIO")" /dev/null "$CASA/.git-credentials"
printf 'https://x-access-token:%s@github.com\n' "$GITHUB_TOKEN_LEITURA" > "$CASA/.git-credentials"
if [[ -d "$CODIGO/.git" ]]; then
  comousuario git -C "$CODIGO" pull -q --ff-only
else
  comousuario git clone -q "https://github.com/$REPO.git" "$CODIGO"
fi

passo "mcpires + Caddy (HTTPS)"
bash "$CODIGO/deploy/instalar.sh" --usuario "$USUARIO" --dominio "$DOMINIO"
# O log de acesso do site já vai para o lixo (mcpires.caddy), mas o log de ERRO do Caddy
# (upstream fora do ar, por exemplo) grava a requisição com a URI: /mcp/<token>/ inteiro.
# Opções globais precisam ser o primeiro bloco do Caddyfile, por isso entram no topo.
CADDYFILE=/etc/caddy/Caddyfile
caddy_log_sem_uri "$CADDYFILE" || falha "não consegui calar o log de erro do Caddy"
caddy validate --config "$CADDYFILE" --adapter caddyfile >/dev/null 2>&1 || falha "Caddyfile inválido depois do bloco de log"
systemctl reload caddy

passo "fábrica (ferramentas fabrica e navegar)"
chown -R "$USUARIO:" /opt/mcpires/fabrica
(cd /opt/mcpires/fabrica && comousuario npm ci --no-audit --no-fund >/dev/null)
# Bibliotecas do sistema como root; o Chromium como o usuário do serviço: instalado por
# root ele iria para /root/.cache e o mcpires (que roda como $USUARIO) não o acharia.
(cd /opt/mcpires/fabrica && npx --yes playwright install-deps chromium >/dev/null)
(cd /opt/mcpires/fabrica && comousuario npx --yes playwright install chromium >/dev/null)
CFG="$CASA/.mcpires/config.toml"
grep -q '^pasta = "/opt/mcpires/fabrica"' "$CFG" \
  || sed -i 's|^# pasta = "~/mcpires/fabrica".*|pasta = "/opt/mcpires/fabrica"|' "$CFG"
grep -q '^instancia = "'"$INSTANCIA"'"' "$CFG" \
  || sed -i 's|^instancia = ""\(.*\)|instancia = "'"$INSTANCIA"'"\1|' "$CFG"

passo "Evolution (WhatsApp)"
# sg: o grupo docker recém-adicionado só vale numa sessão nova; sg abre uma.
comousuario sg docker -c "bash /opt/mcpires/deploy/evolution/instalar.sh --aplicar"
systemctl restart mcpires

if [[ "$RESERVA_MB" -gt 0 ]]; then
passo "reserva-ram (${RESERVA_MB} MB)"
# A Oracle só recolhe uma A1 Always Free se CPU, rede E memória ficarem TODAS abaixo de
# 20% (p95, 7 dias). Segurar ~30% da RAM parado basta e não gasta CPU: medido, o
# stress-ng com --vm-hang 0 usa ~1 s de CPU para preencher e depois zero; sem o
# --vm-hang ele queima um núcleo inteiro. OOMScoreAdjust=1000: se faltar memória, o
# kernel mata a reserva primeiro, nunca a Evolution ou o mcpires.
cat > /etc/systemd/system/reserva-ram.service <<UNIT
[Unit]
Description=reserva-ram: segura ${RESERVA_MB} MB parados para a Oracle não recolher a VM por ociosidade (inversa: vm-gratis-desfazer.sh)
After=multi-user.target
[Service]
ExecStart=/usr/bin/stress-ng --vm 1 --vm-bytes ${RESERVA_MB}M --vm-keep --vm-hang 0 --timeout 0
DynamicUser=yes
Nice=19
CPUSchedulingPolicy=idle
OOMScoreAdjust=1000
Restart=always
RestartSec=30
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now reserva-ram >/dev/null
systemctl restart reserva-ram
else
  systemctl disable --now reserva-ram >/dev/null 2>&1 || true
fi

passo "conferindo portas"
# Para fora só 22/80/443. Docker publica direto na tabela nat (passa por cima do REJECT
# do INPUT), então o que vale é ONDE cada serviço escuta, não só o firewall.
expostas="$(ss -tlnH | portas_expostas)"
[[ -z "$expostas" ]] || falha "escutando fora do 127.0.0.1 além de 22/80/443: $(echo "$expostas" | tr '\n' ' ')"
echo "só 22/80/443 fora do 127.0.0.1"

passo "conferindo de fora"
for _ in $(seq 1 30); do
  curl -fsS -m 5 "https://$DOMINIO/healthz" >/dev/null 2>&1 && break
  sleep 5
done
curl -fsS -m 5 "https://$DOMINIO/healthz" \
  || falha "https://$DOMINIO não respondeu: libere TCP 80 e 443 na Security List da VCN (painel da Oracle) e rode de novo"
echo

cat <<FIM

PRONTO: https://$DOMINIO no ar. Falta só o que é seu (como $USUARIO: sudo -iu $USUARIO):
  1. mcpires token criar claude-ai
     claude.ai -> Settings -> Connectors -> Add custom connector -> https://$DOMINIO/mcp/<token>/
  2. mcpires segredo gravar GITHUB_TOKEN   (token com escrita, para PR, merge e issues)
  3. No Claude: whatsapp_instancias acao="criar" confirmar=True, depois whatsapp_conectar e escaneie o QR
  4. Opcionais: CLOUDFLARE_API_TOKEN, GOOGLE_SERVICE_ACCOUNT_JSON, META_ACCESS_TOKEN (README)
  5. Conferir os critérios de pronto: sudo ~/mcpires/deploy/vm-gratis-conferir.sh
     (de novo depois de um sudo reboot; e em 48 h, Memory Utilization e Cost Analysis no painel)
FIM
