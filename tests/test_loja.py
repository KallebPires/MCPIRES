import json

import httpx2
import pytest

from tests.conftest import chamar

pytestmark = pytest.mark.anyio


class NuvemshopFalsa:
    """Loja com estado: PUT muda o produto de verdade, para testar o desfazer."""

    def __init__(self):
        self.pedidos = []
        self.produtos = {
            1: {"id": 1, "name": {"pt": "Bolsa"}, "description": {"pt": "couro"}, "published": True, "tags": "",
                "variants": [{"id": 10, "price": "199.90", "promotional_price": None, "stock": 5, "sku": "B1"}]},
            2: {"id": 2, "name": {"pt": "Carteira"}, "published": True, "tags": "",
                "variants": [{"id": 20, "price": "59.90", "stock": 0, "sku": "C1"}]},
        }

    def __call__(self, req):
        self.pedidos.append(req)
        assert req.headers["authentication"] == "bearer tok-nuvem" and "mcpires" in req.headers["user-agent"]
        partes = req.url.path.split("/")[3:]  # depois de /v1/<loja>
        if req.method == "GET" and partes == ["products"]:
            if req.url.params.get("page") == "2":
                return httpx2.Response(404, json={"description": "Last page is 1"})
            return httpx2.Response(200, json=list(self.produtos.values()))
        if req.method == "GET" and partes == ["store"]:
            return httpx2.Response(200, json={"name": {"pt": "Minha Loja"}, "main_currency": "BRL"})
        if req.method == "GET" and partes == ["orders"]:
            return httpx2.Response(200, json=[{"id": 7, "number": 101, "status": "open", "total": "199.90",
                                               "customer": {"name": "Ana"}}])
        if partes[0] == "products" and len(partes) >= 2:
            p = self.produtos.get(int(partes[1]))
            if not p:
                return httpx2.Response(404, json={})
            if req.method == "GET":
                return httpx2.Response(200, json=p)
            corpo = json.loads(req.content)
            if len(partes) == 2:
                p.update(corpo)
            else:
                v = next(v for v in p["variants"] if v["id"] == int(partes[3]))
                if "stock" in corpo and corpo["stock"] == -1:
                    return httpx2.Response(422, json={"stock": ["inválido"]})
                v.update(corpo)
            return httpx2.Response(200, json=p)
        return httpx2.Response(404, json={})

    def fabrica(self, **kw):
        return httpx2.AsyncClient(transport=httpx2.MockTransport(self), **kw)


@pytest.fixture
def loja(cfg, cofre):
    cofre.gravar("NUVEMSHOP_TOKEN", "tok-nuvem")
    cfg.lojas = {"bolsas": {"plataforma": "nuvemshop", "loja_id": "123", "segredo": "NUVEMSHOP_TOKEN",
                            "user_agent": "mcpires (eu@exemplo.com)"}}
    return NuvemshopFalsa()


async def test_info_produtos_pedidos(montar, loja):
    srv = montar(loja.fabrica)
    assert (await chamar(srv, "loja_info", loja="bolsas")).dados["nome"] == "Minha Loja"
    r = await chamar(srv, "loja_produtos", loja="bolsas")
    assert r.dados["produtos"][0]["nome"] == "Bolsa" and r.dados["produtos"][0]["variantes"][0]["preco"] == "199.90"
    assert (await chamar(srv, "loja_produtos", loja="bolsas", pagina=2)).dados["produtos"] == []
    assert (await chamar(srv, "loja_pedidos", loja="bolsas")).dados["pedidos"][0]["cliente"] == "Ana"


async def test_aplicar_em_lote_e_desfazer(montar, loja, cfg):
    srv = montar(loja.fabrica)
    mudancas = [{"produto": 1, "variante": 10, "campos": {"preco": "149.90", "estoque": 9}},
                {"produto": 1, "campos": {"nome": "Bolsa Couro"}},
                {"produto": 2, "campos": {"publicado": False}}]
    r = await chamar(srv, "loja_aplicar", loja="bolsas", mudancas=mudancas)
    assert r.dados["executado"] is False
    assert r.dados["detalhes"]["antes"][0]["campos"] == {"preco": "199.90", "estoque": 5}
    assert all(p.method == "GET" for p in loja.pedidos)

    r = await chamar(srv, "loja_aplicar", loja="bolsas", mudancas=mudancas, confirmar=True)
    assert r.dados["aplicadas"] == 3 and r.dados["falhas"] == []
    assert loja.produtos[1]["variants"][0]["price"] == "149.90" and loja.produtos[1]["name"] == {"pt": "Bolsa Couro"}
    assert loja.produtos[2]["published"] is False
    snapshot = r.dados["snapshot"]
    assert (cfg.snapshots / f"{snapshot}.json").exists()
    assert (await chamar(srv, "loja_snapshots")).dados["snapshots"][0]["snapshot"] == snapshot

    assert (await chamar(srv, "loja_desfazer", loja="bolsas", snapshot=snapshot)).dados["executado"] is False
    r = await chamar(srv, "loja_desfazer", loja="bolsas", snapshot=snapshot, confirmar=True)
    assert r.dados["restauradas"] == 3
    assert loja.produtos[1]["variants"][0]["price"] == "199.90" and loja.produtos[1]["variants"][0]["stock"] == 5
    assert loja.produtos[1]["name"] == {"pt": "Bolsa"} and loja.produtos[2]["published"] is True


async def test_falha_parcial_reportada(montar, loja):
    r = await chamar(montar(loja.fabrica), "loja_aplicar", loja="bolsas", confirmar=True, mudancas=[
        {"produto": 1, "variante": 10, "campos": {"estoque": -1}},
        {"produto": 2, "variante": 20, "campos": {"preco": "49.90"}}])
    assert r.dados["aplicadas"] == 1 and "422" in r.dados["falhas"][0]["erro"]


async def test_validacoes(montar, loja):
    srv = montar(loja.fabrica)
    assert (await chamar(srv, "loja_aplicar", loja="outra", mudancas=[])).erro
    assert (await chamar(srv, "loja_aplicar", loja="bolsas", mudancas=[{"produto": 1, "campos": {"preco": "1"}}])).erro
    assert (await chamar(srv, "loja_aplicar", loja="bolsas",
                         mudancas=[{"produto": 1, "variante": 99, "campos": {"preco": "1"}}])).erro
    assert (await chamar(srv, "loja_desfazer", loja="bolsas", snapshot="../../etc")).erro


async def test_shopify(montar, cfg, cofre):
    cofre.gravar("SHOPIFY_TOKEN", "shpat_teste")
    cfg.lojas = {"sp": {"plataforma": "shopify", "dominio": "x.myshopify.com", "segredo": "SHOPIFY_TOKEN"}}
    produto = {"id": 5, "title": "Mochila", "status": "active", "tags": "",
               "variants": [{"id": 50, "price": "300.00", "compare_at_price": None, "sku": "M1"}]}
    pedidos = []

    def api(req):
        pedidos.append(req)
        assert req.headers["x-shopify-access-token"] == "shpat_teste"
        caminho = req.url.path.split("/admin/api/2025-01")[1]
        if caminho == "/products/5.json" and req.method == "GET":
            return httpx2.Response(200, json={"product": produto})
        if req.method == "PUT":
            return httpx2.Response(200, json={})
        return httpx2.Response(404, json={})

    fab = lambda **kw: httpx2.AsyncClient(transport=httpx2.MockTransport(api), **kw)  # noqa: E731
    srv = montar(fab)
    r = await chamar(srv, "loja_aplicar", loja="sp", confirmar=True, mudancas=[
        {"produto": 5, "campos": {"publicado": False, "nome": "Mochila X"}},
        {"produto": 5, "variante": 50, "campos": {"preco": "250.00"}}])
    assert r.dados["aplicadas"] == 2
    assert json.loads(pedidos[-2].content) == {"product": {"id": 5, "status": "draft", "title": "Mochila X"}}
    assert json.loads(pedidos[-1].content) == {"variant": {"id": 50, "price": "250.00"}}
    r = await chamar(srv, "loja_aplicar", loja="sp", confirmar=True,
                     mudancas=[{"produto": 5, "variante": 50, "campos": {"estoque": 3}}])
    assert "inventory_levels" in r.dados["falhas"][0]["erro"]
