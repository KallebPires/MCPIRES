import json

import pytest

from tests.conftest import chamar
from tests.falso_http import HttpFalso

pytestmark = pytest.mark.anyio
TOKEN = "cf_teste"


@pytest.fixture
def cf(cofre, cfg):
    cofre.gravar("CLOUDFLARE_API_TOKEN", TOKEN)
    cfg.cloudflare_conta = "conta1"
    f = HttpFalso(TOKEN)
    f.rota("GET", "/client/v4/zones", {"success": True, "result": [{"name": "genesis.io", "id": "z1", "status": "active"}]})
    return f


async def test_inventario_lista_zonas_e_workers(montar, cf):
    cf.rota("GET", "/client/v4/accounts/conta1/workers/scripts", {"success": True, "result": [
        {"id": "fab-b", "modified_on": "t"}, {"id": "fab-a", "modified_on": "t"}]})
    r = await chamar(montar(http=cf.fabrica), "cloudflare_inventario")
    assert r.dados["zonas"][0]["nome"] == "genesis.io"
    assert [w["nome"] for w in r.dados["workers"]] == ["fab-a", "fab-b"]


async def test_dns_criar_sem_confirmar_nao_chama_a_api(montar, cf):
    r = await chamar(montar(http=cf.fabrica), "cloudflare_dns", acao="criar", dominio="x.genesis.io",
                     nome="x.genesis.io", conteudo="alvo.workers.dev")
    assert r.dados["executado"] is False
    assert all(p.method == "GET" for p in cf.pedidos)


async def test_dns_criar_devolve_a_inversa(montar, cf):
    cf.rota("POST", "/client/v4/zones/z1/dns_records", {"success": True, "result": {"id": "r9"}})
    r = await chamar(montar(http=cf.fabrica), "cloudflare_dns", acao="criar", dominio="x.genesis.io",
                     nome="x.genesis.io", conteudo="alvo.workers.dev", confirmar=True)
    assert r.dados["id"] == "r9" and "apagar" in r.dados["inversa"]
    assert json.loads(cf.pedidos[-1].content)["type"] == "CNAME"


async def test_envelope_com_success_false_vira_erro_legivel(montar, cf):
    cf.rota("POST", "/client/v4/zones/z1/purge_cache", {"success": False, "errors": [{"code": 1, "message": "sem permissão"}]})
    r = await chamar(montar(http=cf.fabrica), "cloudflare_cache", dominio="genesis.io", tudo=True, confirmar=True)
    assert r.erro and "sem permissão" in r.texto


async def test_rest_com_metodo_de_escrita_exige_confirmar(montar, cf):
    r = await chamar(montar(http=cf.fabrica), "cloudflare_rest", metodo="DELETE", caminho="/zones/z1")
    assert r.dados["executado"] is False


async def test_rest_recusa_url_absoluta(montar, cf):
    r = await chamar(montar(http=cf.fabrica), "cloudflare_rest", metodo="GET", caminho="https://evil.com/x")
    assert r.erro


async def test_sem_token_diz_como_gravar(montar, cfg):
    cfg.cloudflare_conta = "conta1"
    r = await chamar(montar(), "cloudflare_inventario")
    assert r.erro and "mcpires segredo gravar CLOUDFLARE_API_TOKEN" in r.texto


async def test_zona_com_br_e_encontrada_pelo_sufixo_certo(montar, cofre, cfg):
    cofre.gravar("CLOUDFLARE_API_TOKEN", TOKEN)
    f = HttpFalso(TOKEN)

    def responder(req):
        f.pedidos.append(req)
        achou = req.url.params.get("name") == "lojinha.com.br"
        res = [{"name": "lojinha.com.br", "id": "zbr"}] if achou else []
        import httpx2
        if req.url.path.endswith("/dns_records"):
            return httpx2.Response(200, json={"success": True, "result": []})
        return httpx2.Response(200, json={"success": True, "result": res})
    import httpx2
    fab = lambda **kw: httpx2.AsyncClient(transport=httpx2.MockTransport(responder), **kw)
    r = await chamar(montar(http=fab), "cloudflare_dns", acao="listar", dominio="www.lojinha.com.br")
    assert r.dados["zona"] == "lojinha.com.br"
    pedidos = [p.url.params.get("name") for p in f.pedidos if p.url.path.endswith("/zones")]
    assert pedidos == ["www.lojinha.com.br", "lojinha.com.br"]
