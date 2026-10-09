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
