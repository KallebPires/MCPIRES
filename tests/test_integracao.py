"""Servidor de verdade (uvicorn numa porta livre) + cliente MCP oficial por HTTP."""

import json
import logging
import socket
import threading
import time

import httpx2
import pytest
import uvicorn
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from mcpires.acesso import Tokens
from mcpires.cofre import CofreArquivos
from mcpires.comum import Recursos
from mcpires.servidor import criar_app

pytestmark = pytest.mark.anyio


def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def servidor(cfg):
    cfg.porta = porta_livre()
    token = Tokens(cfg.tokens).criar("teste")
    app = criar_app(cfg, Recursos(cfg=cfg, cofre=CofreArquivos(cfg.cofre_pasta)))
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=cfg.porta, access_log=False,
                                        log_level="warning", lifespan="on"))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{cfg.porta}", token
    srv.should_exit = True
    t.join(5)


async def test_token_na_url(servidor, cfg, caplog):
    base, token = servidor
    caplog.set_level(logging.DEBUG)
    async with Client(f"{base}/mcp/{token}/") as c:
        nomes = [t.name for t in (await c.list_tools()).tools]
        assert {"executar", "ler_arquivo", "saude", "github_merge", "memoria_buscar"} <= set(nomes)
        r = await c.call_tool("executar", {"comando": "echo integrado"})
        assert r.structured_content["saida"] == "integrado\n"

    linhas = [json.loads(l) for l in cfg.auditoria.read_text().splitlines()]
    assert linhas[-1]["ferramenta"] == "executar" and linhas[-1]["token"] == "teste" and linhas[-1]["ok"]
    assert token not in cfg.auditoria.read_text()
    # o log do lado do servidor nunca mostra o token (o cliente de teste loga a própria URL)
    do_servidor = [r.getMessage() for r in caplog.records
                   if not r.name.startswith(("httpx2", "httpcore2", "mcp.client"))]
    assert not any(token in m for m in do_servidor)


async def test_token_no_cabecalho(servidor):
    base, token = servidor
    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"})
    async with Client(streamable_http_client(f"{base}/mcp", http_client=http)) as c:
        r = await c.call_tool("segredos", {})
        assert r.structured_content["nomes"] == []


async def test_sem_token_healthz_e_trava(servidor, cfg):
    base, token = servidor
    async with httpx2.AsyncClient() as h:
        assert (await h.get(f"{base}/healthz")).json()["status"] == "ok"
        assert (await h.post(f"{base}/mcp", json={})).status_code == 401
        cfg.trava.parent.mkdir(parents=True, exist_ok=True)
        cfg.trava.touch()
        assert (await h.get(f"{base}/healthz")).status_code == 503
        r = await h.post(f"{base}/mcp/{token}/", json={})
        assert r.status_code == 503 and token not in r.text
