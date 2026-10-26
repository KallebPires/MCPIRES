"""Navegador de verdade (Chromium) contra um site local com login por formulário."""

import base64
import os
import stat
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

import pytest

from tests.conftest import chamar

pytest.importorskip("playwright")
pytestmark = pytest.mark.anyio

CHROMIUM = next(iter(sorted(Path("/opt/pw-browsers").glob("chromium-*/chrome-linux/chrome"))), None)


class Site(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _html(self, corpo, status=200, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(corpo.encode())

    def do_GET(self):
        if self.path == "/":
            self._html("<title>Início</title><h1>Olá mundo</h1><p id='p'>parágrafo</p>" + "<div>linha</div>" * 200)
        elif self.path == "/login":
            self._html("<form method=post action=/entrar><input name=u id=u><input name=s id=s type=password>"
                       "<button id=ok>Entrar</button></form>")
        elif self.path == "/painel":
            logado = "sessao=boa" in (self.headers.get("Cookie") or "")
            self._html("<h1 id=bemvindo>Bem-vindo</h1>" if logado else "<h1>Faça login</h1>")
        else:
            self._html("nada", 404)

    def do_POST(self):
        dados = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
        if dados.get("u") == ["kalleb"] and dados.get("s") == ["senha-do-painel-123"]:
            self.send_response(303)
            self.send_header("Set-Cookie", "sessao=boa; Path=/")
            self.send_header("Location", "/painel")
            self.end_headers()
        else:
            self._html("<h1>senha errada</h1>", 401)


@pytest.fixture(scope="module")
def site():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.fixture
def nav(cfg, cofre):
    if CHROMIUM:
        cfg.navegador_executavel = str(CHROMIUM)
    cofre.gravar("PAINEL_USUARIO", "kalleb")
    cofre.gravar("PAINEL_SENHA", "senha-do-painel-123")
    return cfg


async def test_abrir_e_extrair_texto(montar, nav, site):
    r = await chamar(montar(), "navegador_abrir", url=site + "/")
    assert not r.erro, r.texto
    assert r.dados["status"] == 200 and r.dados["titulo"] == "Início" and "Olá mundo" in r.dados["texto"]
    r = await chamar(montar(), "navegador_abrir", url=site + "/", seletor="#p")
    assert r.dados["texto"] == "parágrafo"


async def test_screenshot_pagina_inteira(montar, nav, site):
    from mcp import Client
    async with Client(montar()) as c:
        r = await c.call_tool("navegador_screenshot", {"url": site + "/", "altura": 300})
    img = r.content[0]
    assert img.type == "image" and img.mime_type == "image/png"
    png = base64.b64decode(img.data)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    altura = int.from_bytes(png[20:24], "big")
    assert altura > 300  # página inteira, maior que a janela
    assert list(nav.capturas.glob("*.png"))


async def test_login_salva_sessao_e_reaproveita(montar, nav, site):
    srv = montar()
    r = await chamar(srv, "navegador_abrir", url=site + "/painel")
    assert "Faça login" in r.dados["texto"]
    r = await chamar(srv, "navegador_login", sessao="painel", url=site + "/login",
                     usuario_segredo="PAINEL_USUARIO", senha_segredo="PAINEL_SENHA",
                     seletor_usuario="#u", seletor_senha="#s", seletor_enviar="#ok",
                     sucesso_seletor="#bemvindo")
    assert not r.erro, r.texto
    assert "senha-do-painel-123" not in r.texto and r.dados["cookies"] == 1
    arquivo = nav.navegador_sessoes / "painel.json"
    assert stat.S_IMODE(arquivo.stat().st_mode) == 0o600
    r = await chamar(srv, "navegador_abrir", url=site + "/painel", sessao="painel")
    assert "Bem-vindo" in r.dados["texto"]
    assert (await chamar(srv, "navegador_sessoes")).dados["sessoes"] == ["painel"]
    # cookies da sessão são bloqueados para as ferramentas de arquivo
    assert (await chamar(srv, "ler_arquivo", caminho=str(arquivo))).erro
    assert (await chamar(srv, "navegador_sair", sessao="painel")).dados["apagada"]
    assert not arquivo.exists()


async def test_login_errado_falha(montar, nav, site):
    nav_cofre = montar()
    r = await chamar(nav_cofre, "navegador_login", sessao="ruim", url=site + "/login",
                     usuario_segredo="PAINEL_USUARIO", senha_segredo="PAINEL_USUARIO",
                     seletor_usuario="#u", seletor_senha="#s", seletor_enviar="#ok",
                     sucesso_seletor="#bemvindo", tempo=3)
    assert r.erro and not (nav.navegador_sessoes / "ruim.json").exists()


async def test_so_http(montar, nav):
    for url in ("file:///etc/passwd", "chrome://settings", "javascript:alert(1)"):
        assert (await chamar(montar(), "navegador_abrir", url=url)).erro
    assert (await chamar(montar(), "navegador_abrir", url="http://127.0.0.1:9/", sessao="nao-existe")).erro
