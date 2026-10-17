import shutil
from pathlib import Path

import pytest
from mcp import Client

from tests.conftest import chamar

pytestmark = pytest.mark.anyio
RAIZ = Path(__file__).resolve().parents[1]
TEM_NAVEGADOR = shutil.which("node") and (RAIZ / "fabrica" / "node_modules" / "playwright").exists()


async def test_navegar_recusa_esquema_que_nao_e_http(montar, cfg):
    cfg.fabrica_pasta = RAIZ / "fabrica"
    r = await chamar(montar(cfg_=cfg), "navegar", url="file:///etc/passwd")
    assert r.erro and "http" in r.texto


async def test_navegar_sem_fabrica_configurada_e_recusado(montar):
    r = await chamar(montar(), "navegar", url="https://example.com")
    assert r.erro and "fabrica.pasta" in r.texto


@pytest.mark.skipif(not TEM_NAVEGADOR, reason="sem Node/Playwright da fábrica instalados")
async def test_navegar_devolve_imagem_png_de_um_site_local(montar, cfg, tmp_path):
    # Servidor local: o teste não depende de internet.
    import http.server
    import socketserver
    import threading
    (tmp_path / "index.html").write_text("<title>Teste MCP</title><h1>olá</h1>", encoding="utf-8")
    handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=str(tmp_path), **k)
    # Servidor com threads: o Chromium abre conexões em paralelo e um servidor de
    # uma conexão por vez trava a página até o tempo-limite.
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler) as srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        cfg.fabrica_pasta = RAIZ / "fabrica"
        async with Client(montar(cfg_=cfg)) as c:
            r = await c.call_tool("navegar", {"url": f"http://127.0.0.1:{srv.server_address[1]}/"})
        srv.shutdown()
    assert not r.is_error, r.content
    tipos = [b.type for b in r.content]
    assert "image" in tipos
    assert "Teste MCP" in r.content[0].text
