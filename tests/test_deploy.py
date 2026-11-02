"""Garantias estáticas dos arquivos de deploy."""

import subprocess
from pathlib import Path

DEPLOY = Path(__file__).parent.parent / "deploy"


def test_caddy_nao_loga_acesso_e_faz_streaming():
    texto = (DEPLOY / "mcpires.caddy").read_text()
    assert "output discard" in texto
    assert "flush_interval -1" in texto
    assert "__DOMINIO__" in texto and "__PORTA__" in texto


def test_unit_sem_usuario_fixo():
    texto = (DEPLOY / "mcpires.service").read_text()
    assert "User=__USUARIO__" in texto and "mcpires servir" in texto


def test_scripts_validos_e_inversos():
    for nome in ("instalar.sh", "desinstalar.sh"):
        subprocess.run(["bash", "-n", str(DEPLOY / nome)], check=True)
    desinstalar = (DEPLOY / "desinstalar.sh").read_text()
    for desfaz in ("/etc/systemd/system/mcpires.service", "/etc/caddy/sites/mcpires.caddy", "/opt/mcpires"):
        assert desfaz in desinstalar


def test_evolution_so_escuta_localmente_e_tem_inversa():
    pasta = DEPLOY / "evolution"
    compose = (pasta / "compose.yml").read_text()
    # A API da Evolution manda mensagem em nome do número: exposta, vira disparador aberto.
    assert '"127.0.0.1:${EVOLUTION_PORTA:-8080}:8080"' in compose
    assert 'WEBHOOK_GLOBAL_ENABLED: "false"' in compose
    for nome in ("instalar.sh", "desinstalar.sh"):
        subprocess.run(["bash", "-n", str(pasta / nome)], check=True)
    instalar = (pasta / "instalar.sh").read_text()
    # A chave entra no cofre por stdin; nenhum echo do valor (só o tamanho).
    assert "mcpires segredo gravar EVOLUTION_API_KEY" in instalar and 'echo "$K"' not in instalar
    assert "docker compose" in (pasta / "desinstalar.sh").read_text()




def test_vm_gratis_nao_poe_token_na_url_do_repositorio():
    texto = (DEPLOY / "vm-gratis.sh").read_text()
    assert "credential.helper store" in texto
    assert "git clone -q \"https://github.com/$REPO.git\"" in texto
    assert "x-access-token:%s@github.com" in texto  # só dentro do .git-credentials 0600


def test_vm_gratis_instala_o_chromium_como_o_usuario_do_servico():
    texto = (DEPLOY / "vm-gratis.sh").read_text()
    assert "comousuario npx --yes playwright install chromium" in texto
    assert "--with-deps" not in texto


def test_vm_gratis_seco_nao_exige_root_e_recusa_subdominio_torto():
    env = {"PATH": "/usr/bin:/bin", "DUCKDNS_TOKEN": "x", "GITHUB_TOKEN_LEITURA": "y"}
    ok = subprocess.run(["bash", str(DEPLOY / "vm-gratis.sh"), "--seco"], env={**env, "DUCKDNS_SUBDOMINIO": "meumcp"},
                        capture_output=True, text=True)
    assert ok.returncode == 0 and "meumcp.duckdns.org" in ok.stdout and "SECO" in ok.stdout
    torto = subprocess.run(["bash", str(DEPLOY / "vm-gratis.sh"), "--seco"],
                           env={**env, "DUCKDNS_SUBDOMINIO": "Meu_MCP"}, capture_output=True, text=True)
    assert torto.returncode != 0 and "inválido" in torto.stderr


def test_vm_gratis_tem_inversa_que_desfaz_cada_peca():
    subprocess.run(["bash", "-n", str(DEPLOY / "vm-gratis.sh")], check=True)
    subprocess.run(["bash", "-n", str(DEPLOY / "vm-gratis-desfazer.sh")], check=True)
    desfaz = (DEPLOY / "vm-gratis-desfazer.sh").read_text()
    for peca in ("evolution/desinstalar.sh", "deploy/desinstalar.sh", "duckdns.timer", "/etc/duckdns.env",
                 "iptables -D INPUT", ".git-credentials"):
        assert peca in desfaz, peca


# --- Funções do vm-gratis.sh, carregadas sem rodar a instalação (a mesma cópia que a
# --- instalação e a inversa usam). Arquivos de exemplo no formato real da Oracle/Ubuntu.
REGRAS_ORACLE = """*filter
:INPUT ACCEPT [0:0]
:FORWARD ACCEPT [0:0]
:OUTPUT ACCEPT [0:0]
-A INPUT -m state --state RELATED,ESTABLISHED -j ACCEPT
-A INPUT -p icmp -j ACCEPT
-A INPUT -i lo -j ACCEPT
-A INPUT -p udp --sport 123 -j ACCEPT
-A INPUT -p tcp -m state --state NEW -m tcp --dport 22 -j ACCEPT
-A INPUT -j REJECT --reject-with icmp-host-prohibited
-A FORWARD -j REJECT --reject-with icmp-host-prohibited
COMMIT
"""
CADDYFILE_UBUNTU = "# The Caddyfile...\n\n:80 {\n\troot * /usr/share/caddy\n\tfile_server\n}\n\nimport sites/*.caddy  # mcpires\n"


def funcao(chamada: str, entrada: str = "") -> subprocess.CompletedProcess:
    script = f"set -euo pipefail; VM_GRATIS_SO_FUNCOES=1 source {DEPLOY / 'vm-gratis.sh'}; {chamada}"
    return subprocess.run(["bash", "-c", script], input=entrada, capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin"})


def test_portas_entram_antes_do_reject_senao_nunca_seriam_alcancadas(tmp_path):
    arq = tmp_path / "rules.v4"
    arq.write_text(REGRAS_ORACLE)
    assert funcao(f"portas_no_arquivo abrir {arq}; portas_no_arquivo abrir {arq}").returncode == 0
    linhas = arq.read_text().splitlines()
    rej = linhas.index("-A INPUT -j REJECT --reject-with icmp-host-prohibited")
    for p in (80, 443):
        regra = f"-A INPUT -p tcp -m state --state NEW -m tcp --dport {p} -j ACCEPT"
        assert linhas.count(regra) == 1 and linhas.index(regra) < rej  # idempotente e antes do REJECT


def test_firewall_nao_salva_as_chains_do_docker():
    # netfilter-persistent save gravaria DOCKER/DOCKER-USER, que voltariam no boot antes do
    # próprio Docker e quebrariam a rede dos containers.
    import re
    chamada = re.compile(r"(^|[;&|]\s*|then\s+)netfilter-persistent\s+save")
    for nome in ("vm-gratis.sh", "vm-gratis-desfazer.sh"):
        linhas = [l.strip() for l in (DEPLOY / nome).read_text().splitlines() if not l.strip().startswith("#")]
        assert not [l for l in linhas if chamada.search(l)], nome


def test_fechar_portas_devolve_o_rules_v4_original(tmp_path):
    arq = tmp_path / "rules.v4"
    arq.write_text(REGRAS_ORACLE)
    assert funcao(f"portas_no_arquivo abrir {arq}; portas_no_arquivo fechar {arq}; "
                  f"portas_no_arquivo fechar {tmp_path / 'nao-existe'}").returncode == 0
    assert arq.read_text() == REGRAS_ORACLE


def test_rules_v4_sem_reject_falha_em_vez_de_fingir_que_abriu(tmp_path):
    arq = tmp_path / "rules.v4"
    arq.write_text("*filter\nCOMMIT\n")
    assert funcao(f"portas_no_arquivo abrir {arq}").returncode != 0


def test_log_de_erro_do_caddy_nao_grava_a_uri_com_token_e_tem_inversa(tmp_path):
    arq = tmp_path / "Caddyfile"
    arq.write_text(CADDYFILE_UBUNTU)
    assert funcao(f"caddy_log_sem_uri {arq}; caddy_log_sem_uri {arq}").returncode == 0
    texto = arq.read_text()
    assert texto.startswith("{\n\tlog default {\n\t\texclude http.log.error http.handlers.reverse_proxy")
    assert texto.count("exclude http.log.error") == 1
    assert funcao(f"caddy_log_padrao {arq}; caddy_log_padrao {arq}").returncode == 0
    assert arq.read_text() == CADDYFILE_UBUNTU


def test_caddyfile_com_bloco_global_proprio_nao_ganha_um_segundo(tmp_path):
    arq = tmp_path / "Caddyfile"
    arq.write_text("{\n\temail eu@x.com\n}\n:80 {\n}\n")
    r = funcao(f"caddy_log_sem_uri {arq}")
    assert r.returncode != 0 and "já tem bloco global" in r.stderr
    assert arq.read_text().count("{\n") == 2  # intacto


def test_so_22_80_443_podem_escutar_fora_do_loopback():
    ss = "\n".join([
        "LISTEN 0 4096 127.0.0.53%lo:53 0.0.0.0:*",  # systemd-resolved: o %lo derrubava a 1ª versão
        "LISTEN 0 4096 127.0.0.1:8080 0.0.0.0:*", "LISTEN 0 4096 [::1]:5432 [::]:*",
        "LISTEN 0 4096 0.0.0.0:22 0.0.0.0:*", "LISTEN 0 4096 *:443 *:*", "LISTEN 0 4096 *:80 *:*",
    ])
    assert funcao("portas_expostas", ss).stdout.strip() == ""
    vazando = ss + "\nLISTEN 0 4096 0.0.0.0:8080 0.0.0.0:*\nLISTEN 0 64 [::]:111 [::]:*\nLISTEN 0 4096 0.0.0.0:2222 0.0.0.0:*"
    assert funcao("portas_expostas", vazando).stdout.split() == ["0.0.0.0:8080", "[::]:111", "0.0.0.0:2222"]


def test_reserva_ram_segura_memoria_sem_queimar_cpu():
    # Medido: sem --vm-hang 0 o stress-ng queima um núcleo inteiro (10 s de CPU em 10 s);
    # com ele, ~1 s para preencher e depois zero.
    texto = (DEPLOY / "vm-gratis.sh").read_text()
    assert "stress-ng --vm 1 --vm-bytes ${RESERVA_MB}M --vm-keep --vm-hang 0 --timeout 0" in texto
    for chave in ("Nice=19", "CPUSchedulingPolicy=idle", "Restart=always", "OOMScoreAdjust=1000"):
        assert chave in texto, chave
    assert "--cpu" not in texto.split("reserva-ram")[1]  # nada de stress de CPU
    assert "reserva-ram.service" in (DEPLOY / "vm-gratis-desfazer.sh").read_text()


def test_reserva_ram_recusa_tamanho_que_nao_e_numero():
    env = {"PATH": "/usr/bin:/bin", "DUCKDNS_SUBDOMINIO": "meumcp", "DUCKDNS_TOKEN": "x",
           "GITHUB_TOKEN_LEITURA": "y", "RESERVA_RAM_MB": "3,5G"}
    r = subprocess.run(["bash", str(DEPLOY / "vm-gratis.sh"), "--seco"], env=env, capture_output=True, text=True)
    assert r.returncode != 0 and "RESERVA_RAM_MB" in r.stderr


def test_conferir_nunca_poe_token_em_argumento_de_processo():
    # Argumento de processo aparece no ps para qualquer usuário da máquina.
    texto = (DEPLOY / "vm-gratis-conferir.sh").read_text()
    subprocess.run(["bash", "-n", str(DEPLOY / "vm-gratis-conferir.sh")], check=True)
    assert "--preserve-env=URL_CONF" in texto and "-K -" in texto
    assert 'grep -qF "$TOKEN"' not in texto and 'grep -rqF "$TOKEN"' not in texto
    assert 'curl -s -m 15 -o /dev/null -w \'%{http_code}\' -X POST "$BASE/mcp/$TOKEN' not in texto
    for criterio in ("sem token: 401", "token errado: 401", "token revogado: 401", "listou", "subiu",
                     "VM.Standard.A1.Flex", "Cost Analysis", "Memory Utilization", "nmap"):
        assert criterio in texto, criterio


def test_workflows_fixam_o_sistema_do_runner():
    # 2026-11-02: o GitHub trocou o ubuntu-latest para 26.04 e o Playwright 1.56 não
    # instala o Chromium lá; caíram de uma vez semanal, deploy, pedido-site, ajuste,
    # mensal e fabrica, sem nenhuma mudança no código. Sistema do runner é dependência:
    # fixa, e troca por PR, com o CI provando.
    import re
    pasta = DEPLOY.parent / ".github"
    for arq in sorted(pasta.rglob("*.yml")):
        for n, linha in enumerate(arq.read_text().splitlines(), 1):
            m = re.search(r"runs-on:\s*(\S+)", linha)
            if m:
                assert m.group(1) == "ubuntu-24.04", f"{arq.name}:{n} usa {m.group(1)}"
