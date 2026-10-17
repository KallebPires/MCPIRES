import json

import httpx2
import pytest

from mcpires.acesso import Tokens
from mcpires.portao import CHAVE_TOKEN, Portao, separar_caminho

pytestmark = pytest.mark.anyio


class Interno:
    def __init__(self):
        self.scopes = []

    async def __call__(self, scope, receive, send):
        self.scopes.append(scope)
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"interno"})


@pytest.fixture
def cenario(tmp_path):
    tokens = Tokens(tmp_path / "tokens.json")
    token = tokens.criar("pc")
    interno = Interno()
    trava = tmp_path / "DESLIGADO"
    portao = Portao(interno, tokens, trava, versao="1.2.3")
    cliente = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=portao), base_url="http://teste")
    return cliente, interno, token, trava


def test_separar_caminho():
    assert separar_caminho("/mcp") == (True, None)
    assert separar_caminho("/mcp/") == (True, None)
    assert separar_caminho("/mcp/abc") == (True, "abc")
    assert separar_caminho("/mcp/abc/") == (True, "abc")
    assert separar_caminho("/mcp/abc/def") == (False, None)
    assert separar_caminho("/outra") == (False, None)


async def test_healthz_publico(cenario):
    cliente, interno, _, _ = cenario
    r = await cliente.get("/healthz")
    assert r.status_code == 200 and r.json() == {"status": "ok", "versao": "1.2.3"}
    assert interno.scopes == []


async def test_sem_token_ou_token_errado_401(cenario):
    cliente, interno, token, _ = cenario
    assert (await cliente.post("/mcp")).status_code == 401
    assert (await cliente.post("/mcp", headers={"Authorization": "Bearer errado"})).status_code == 401
    r = await cliente.post("/mcp/errado/")
    assert r.status_code == 401 and "errado" not in r.text
    assert interno.scopes == []


async def test_token_no_cabecalho(cenario):
    cliente, interno, token, _ = cenario
    r = await cliente.post("/mcp", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    scope = interno.scopes[0]
    assert scope["path"] == "/mcp" and scope[CHAVE_TOKEN] == "pc"
    assert all(k.lower() != b"authorization" for k, _ in scope["headers"])


async def test_token_na_url_some_do_scope(cenario):
    cliente, interno, token, _ = cenario
    r = await cliente.post(f"/mcp/{token}/")
    assert r.status_code == 200
    scope = interno.scopes[0]
    assert scope["path"] == "/mcp" and scope["raw_path"] == b"/mcp"
    assert token not in json.dumps({k: str(v) for k, v in scope.items()})
    assert scope[CHAVE_TOKEN] == "pc"


async def test_fora_do_mcp_404_mesmo_sem_token(cenario):
    cliente, _, token, _ = cenario
    assert (await cliente.get("/.well-known/oauth-protected-resource")).status_code == 404
    assert (await cliente.get(f"/mcp/{token}/extra")).status_code == 404


async def test_trava_desliga_tudo(cenario):
    cliente, interno, token, trava = cenario
    trava.touch()
    for r in [await cliente.get("/healthz"),
              await cliente.post("/mcp", headers={"Authorization": f"Bearer {token}"}),
              await cliente.post(f"/mcp/{token}/")]:
        assert r.status_code == 503 and r.json() == {"status": "desligado"}
    assert interno.scopes == []
    trava.unlink()
    assert (await cliente.get("/healthz")).status_code == 200
