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


def test_lastro_sempre_de_pe_e_primeiro_a_morrer():
    texto = (DEPLOY / "mcpires-lastro.service").read_text()
    assert "Restart=always" in texto and "OOMScoreAdjust=1000" in texto and "Nice=19" in texto
    assert "mcpires lastro" in texto and "User=__USUARIO__" in texto


def test_scripts_validos_e_inversos():
    for nome in ("instalar.sh", "desinstalar.sh"):
        subprocess.run(["bash", "-n", str(DEPLOY / nome)], check=True)
    desinstalar = (DEPLOY / "desinstalar.sh").read_text()
    for desfaz in ('/etc/systemd/system/$unit.service', "mcpires-lastro", "cloudflared service uninstall",
                   "/etc/caddy/sites/mcpires.caddy", "/opt/mcpires"):
        assert desfaz in desinstalar
    instalar = (DEPLOY / "instalar.sh").read_text()
    assert "read -rsp" in instalar  # token do túnel nunca vai pra argv do script nem pro histórico
    assert "mcpires-instalou-cloudflared" in instalar and "mcpires-instalou-cloudflared" in desinstalar
