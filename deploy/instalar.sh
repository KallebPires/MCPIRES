#!/usr/bin/env bash
# Instala o mcpires em Debian/Ubuntu (x86 ou ARM, ex.: Oracle Always Free A1):
# código em /opt/mcpires, serviço systemd rodando como seu usuário e HTTPS por
# Cloudflare Tunnel (padrão, sem porta aberta nem IP fixo) ou por Caddy.
#
#   sudo ./deploy/instalar.sh --usuario EU --dominio mcp.seudominio.com [--lastro]
#   sudo ./deploy/instalar.sh --usuario EU --dominio mcp.seudominio.com --modo caddy
#
#   --modo tunel   (padrão) pede o token do túnel (Cloudflare Zero Trust -> Tunnels)
#   --modo caddy   HTTPS com Let's Encrypt; precisa das portas 80/443 abertas
#   --lastro       liga o serviço que mantém a VM acima da linha de ociosidade da Oracle
#   --terraform    instala o Terraform (repositório oficial da HashiCorp)
#   --sem-navegador não instala o Chromium do Playwright (~300 MB)
#   --porta N      porta local do mcpires (padrão 8765)
#
# Desfaz tudo com deploy/desinstalar.sh (os dados em ~/.mcpires ficam).
set -euo pipefail

USUARIO="${SUDO_USER:-}"
DOMINIO=""
PORTA="8765"
MODO="tunel"
LASTRO=0
TERRAFORM=0
NAVEGADOR=1
while [[ $# -gt 0 ]]; do
  case "$1" in
    --usuario) USUARIO="$2"; shift 2 ;;
    --dominio) DOMINIO="$2"; shift 2 ;;
    --porta) PORTA="$2"; shift 2 ;;
    --modo) MODO="$2"; shift 2 ;;
    --lastro) LASTRO=1; shift ;;
    --terraform) TERRAFORM=1; shift ;;
    --sem-navegador) NAVEGADOR=0; shift ;;
    -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
    *) echo "opção desconhecida: $1" >&2; exit 2 ;;
  esac
done

[[ $EUID -eq 0 ]] || { echo "rode com sudo" >&2; exit 1; }
[[ -n "$USUARIO" ]] || { echo "informe --usuario" >&2; exit 1; }
[[ -n "$DOMINIO" ]] || { echo "informe --dominio" >&2; exit 1; }
[[ "$MODO" == "tunel" || "$MODO" == "caddy" ]] || { echo "--modo é tunel ou caddy" >&2; exit 1; }
id "$USUARIO" >/dev/null 2>&1 || { echo "usuário inexistente: $USUARIO" >&2; exit 1; }

ORIGEM="$(cd "$(dirname "$0")/.." && pwd)"
CASA="$(getent passwd "$USUARIO" | cut -d: -f6)"
HOME_MCP="$CASA/.mcpires"

TOKEN_TUNEL=""
if [[ "$MODO" == "tunel" ]] && ! systemctl is-enabled cloudflared >/dev/null 2>&1; then
  # lido sem eco e nunca impresso; o cloudflared guarda no próprio serviço dele
  read -rsp "token do Cloudflare Tunnel (não aparece): " TOKEN_TUNEL; echo
  [[ -n "$TOKEN_TUNEL" ]] || { echo "token vazio" >&2; exit 1; }
fi

echo "==> dependências do sistema"
apt-get update -qq
apt-get install -y -qq python3 python3-venv git curl gnupg >/dev/null
if [[ "$MODO" == "tunel" ]] && ! command -v cloudflared >/dev/null; then
  install -d -m 0755 /usr/share/keyrings
  curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg -o /usr/share/keyrings/cloudflare-main.gpg
  echo 'deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main' \
    > /etc/apt/sources.list.d/cloudflared.list
  apt-get update -qq && apt-get install -y -qq cloudflared >/dev/null
  touch /etc/mcpires-instalou-cloudflared  # o desinstalar.sh só remove o que nós pusemos
fi
if [[ "$MODO" == "caddy" ]] && ! command -v caddy >/dev/null; then
  apt-get install -y -qq debian-keyring debian-archive-keyring apt-transport-https >/dev/null
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
    | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
    > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -qq && apt-get install -y -qq caddy >/dev/null
fi
if [[ $TERRAFORM -eq 1 ]] && ! command -v terraform >/dev/null; then
  curl -fsSL https://apt.releases.hashicorp.com/gpg | gpg --dearmor --yes -o /usr/share/keyrings/hashicorp.gpg
  echo "deb [signed-by=/usr/share/keyrings/hashicorp.gpg] https://apt.releases.hashicorp.com $(. /etc/os-release && echo "$VERSION_CODENAME") main" \
    > /etc/apt/sources.list.d/hashicorp.list
  apt-get update -qq && apt-get install -y -qq terraform >/dev/null
  touch /etc/mcpires-instalou-terraform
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
if [[ $NAVEGADOR -eq 1 ]]; then
  /opt/mcpires/.venv/bin/pip install -q "/opt/mcpires[navegador]"
  # Chromium + bibliotecas do sistema, numa pasta fixa que o serviço enxerga
  PLAYWRIGHT_BROWSERS_PATH=/opt/mcpires/navegadores /opt/mcpires/.venv/bin/playwright install --with-deps chromium >/dev/null
else
  /opt/mcpires/.venv/bin/pip install -q /opt/mcpires
fi
ln -sf /opt/mcpires/.venv/bin/mcpires /usr/local/bin/mcpires

echo "==> estado em $HOME_MCP"
install -d -m 700 -o "$USUARIO" -g "$(id -gn "$USUARIO")" "$HOME_MCP"
if [[ ! -f "$HOME_MCP/config.toml" ]]; then
  sed -e "s/^dominio = \"\"/dominio = \"$DOMINIO\"/" -e "s/^porta = 8765/porta = $PORTA/" \
    /opt/mcpires/config.exemplo.toml > "$HOME_MCP/config.toml"
  chown "$USUARIO:" "$HOME_MCP/config.toml"
  chmod 600 "$HOME_MCP/config.toml"
fi

instalar_unit() {  # $1 = nome do arquivo em deploy/
  sed -e "s|__USUARIO__|$USUARIO|g" -e "s|__HOME__|$CASA|g" \
    "/opt/mcpires/deploy/$1" > "/etc/systemd/system/$1"
}

echo "==> serviço systemd"
instalar_unit mcpires.service
if [[ $LASTRO -eq 1 ]]; then
  instalar_unit mcpires-lastro.service
fi
systemctl daemon-reload
systemctl enable --now mcpires
systemctl restart mcpires
if [[ $LASTRO -eq 1 ]]; then
  systemctl enable --now mcpires-lastro
  systemctl restart mcpires-lastro
  # a Oracle mede pela Oracle Cloud Agent; sem o plugin de monitoramento ela não vê a memória
  if command -v snap >/dev/null && ! snap list oracle-cloud-agent >/dev/null 2>&1; then
    echo "AVISO: oracle-cloud-agent não encontrado. No console, em Instância -> Oracle Cloud Agent,"
    echo "       deixe 'Compute Instance Monitoring' ligado, senão a Oracle não enxerga o uso de memória."
  fi
fi

if [[ "$MODO" == "tunel" ]]; then
  echo "==> Cloudflare Tunnel"
  if [[ -n "$TOKEN_TUNEL" ]]; then
    cloudflared service install "$TOKEN_TUNEL" >/dev/null
    TOKEN_TUNEL=""
  fi
  systemctl enable --now cloudflared >/dev/null
else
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
fi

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
FIM
if [[ "$MODO" == "tunel" ]]; then
  echo "  (no painel do túnel, o Public Hostname $DOMINIO deve apontar para http://localhost:$PORTA)"
fi
cat <<FIM

claude.ai -> Settings -> Connectors -> Add custom connector:
  URL: https://$DOMINIO/mcp/<token>/
FIM
