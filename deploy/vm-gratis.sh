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
SECO=0; [[ "${1:-}" == "--seco" ]] && SECO=1

falha() { echo "ERRO: $*" >&2; exit 1; }
passo() { echo; echo "==> $*"; }

[[ -n "$SUB" ]] || falha "defina DUCKDNS_SUBDOMINIO (só o nome, sem .duckdns.org)"
[[ "$SUB" =~ ^[a-z0-9-]{1,63}$ ]] || falha "DUCKDNS_SUBDOMINIO inválido: use só letras minúsculas, números e -"
[[ -n "${DUCKDNS_TOKEN:-}" ]] || falha "defina DUCKDNS_TOKEN (duckdns.org, depois de entrar, no topo da página)"
[[ -n "${GITHUB_TOKEN_LEITURA:-}" ]] || falha "defina GITHUB_TOKEN_LEITURA (token fine-grained só com Contents: Read no $REPO)"
DOMINIO="$SUB.duckdns.org"

if [[ $SECO -eq 1 ]]; then
  cat <<PLANO
SECO: nada alterado. Faria, na ordem:
  1. firewall local: libera 80 e 443 (a imagem Ubuntu da Oracle bloqueia por iptables)
  2. DuckDNS: $DOMINIO aponta para este IP, conferido a cada 5 min (timer systemd)
  3. Docker + compose; Node 22
  4. código de $REPO em /home/$USUARIO/mcpires (token só de leitura, guardado 0600)
  5. deploy/instalar.sh: mcpires em /opt/mcpires, serviço, Caddy com HTTPS em $DOMINIO
  6. fábrica: npm ci + Chromium (ferramentas fabrica e navegar)
  7. Evolution (WhatsApp) em 127.0.0.1:8080, instância padrão "$INSTANCIA"
  8. confere https://$DOMINIO/healthz de fora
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
for p in 80 443; do
  iptables -C INPUT -p tcp --dport "$p" -m state --state NEW -j ACCEPT 2>/dev/null \
    || iptables -I INPUT 5 -p tcp --dport "$p" -m state --state NEW -j ACCEPT
done
if command -v netfilter-persistent >/dev/null; then netfilter-persistent save >/dev/null 2>&1 || true; fi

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
apt-get install -y -qq ca-certificates curl git python3 python3-venv docker.io >/dev/null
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
FIM
