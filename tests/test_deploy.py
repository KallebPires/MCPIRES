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


def test_vm_gratis_libera_80_e_443_no_iptables_da_oracle():
    # Sem isso o Caddy não tira certificado: a imagem Ubuntu da Oracle rejeita tudo
    # menos a 22, mesmo com a Security List da VCN aberta.
    texto = (DEPLOY / "vm-gratis.sh").read_text()
    assert "for p in 80 443" in texto and "-j ACCEPT" in texto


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
