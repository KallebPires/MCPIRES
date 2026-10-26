from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest
from mcp import Client

from mcpires.auditoria import Auditoria
from mcpires.cofre import CofreArquivos
from mcpires.comum import Recursos
from mcpires.config import carregar
from mcpires.servidor import criar_mcp


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def cfg(tmp_path):
    (tmp_path / "trabalho").mkdir()
    (tmp_path / "claude").mkdir()
    return carregar({
        "MCPIRES_HOME": str(tmp_path / "home"),
        "MCPIRES__MAQUINA__PASTA_PADRAO": str(tmp_path / "trabalho"),
        "MCPIRES__MEMORIA__PASTA": str(tmp_path / "claude"),
    })


@pytest.fixture
def cofre(cfg):
    return CofreArquivos(cfg.cofre_pasta)


@dataclass
class Resp:
    dados: dict[str, Any] | None
    erro: bool
    texto: str


async def chamar(srv, _ferramenta: str, **args: Any) -> Resp:
    async with Client(srv) as c:
        r = await c.call_tool(_ferramenta, args)
    texto = r.content[0].text if r.content else ""
    return Resp(r.structured_content, bool(r.is_error), texto)


@pytest.fixture
def montar(cfg, cofre):
    def _montar(http=None, cfg_=None):
        c = cfg_ or cfg
        rec = Recursos(cfg=c, cofre=cofre, http=http)
        return criar_mcp(rec, Auditoria(c.auditoria, mascarar=cofre.mascarar))
    return _montar


class HttpFalso:
    """API HTTP de mentira: rotas (método, caminho) -> (status, corpo) ou função(req)."""

    def __init__(self, token: str):
        import httpx2
        self.httpx2 = httpx2
        self.token = token
        self.pedidos = []
        self.rotas = {}

    def rota(self, metodo, caminho, corpo, status=200):
        self.rotas[(metodo, caminho)] = (status, corpo)

    def __call__(self, req):
        self.pedidos.append(req)
        assert req.headers["authorization"] == f"Bearer {self.token}"
        chave = (req.method, req.url.path)
        if chave not in self.rotas:
            return self.httpx2.Response(404, json={"success": False, "errors": [{"code": 7003, "message": "rota"}]})
        status, corpo = self.rotas[chave]
        if callable(corpo):
            corpo = corpo(req)
        return self.httpx2.Response(status, json=corpo)

    def fabrica(self, **kw):
        return self.httpx2.AsyncClient(transport=self.httpx2.MockTransport(self), **kw)

    def metodos(self):
        return [(p.method, p.url.path) for p in self.pedidos]
