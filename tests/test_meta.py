import json
from urllib.parse import parse_qs

import pytest

from mcpires.auditoria import Auditoria
from mcpires.comum import Recursos
from mcpires.servidor import criar_mcp
from tests.conftest import HttpFalso, chamar

pytestmark = pytest.mark.anyio

TOKEN = "EAAG-token-meta-de-teste"
V = "/v23.0"


@pytest.fixture
def mt(cofre, cfg):
    cofre.gravar("META_TOKEN", TOKEN)
    cfg.meta_pagina, cfg.meta_instagram, cfg.meta_catalogo = "PAG", "IG", "CAT"
    return HttpFalso(TOKEN)


def form(req):
    return {k: v[0] for k, v in parse_qs(req.content.decode()).items()}


def montar_meta(cfg, cofre, f, esperas=None):
    async def dormir(s):
        if esperas is not None:
            esperas.append(s)
    rec = Recursos(cfg=cfg, cofre=cofre, http=f.fabrica, extras={"dormir": dormir})
    return criar_mcp(rec, Auditoria(cfg.auditoria))


async def test_posts_das_duas_redes(montar, mt):
    mt.rota("GET", f"{V}/PAG/posts", {"data": [{"id": "PAG_1", "message": "oi", "created_time": "t"}]})
    mt.rota("GET", f"{V}/IG/media", {"data": [{"id": "M1", "caption": "foto", "media_type": "IMAGE",
                                               "like_count": 3}]})
    srv = montar(mt.fabrica)
    assert (await chamar(srv, "meta_posts", rede="facebook")).dados["posts"][0]["texto"] == "oi"
    r = await chamar(srv, "meta_posts")
    assert r.dados["posts"][0] == {"id": "M1", "texto": "foto", "tipo": "IMAGE", "data": None, "link": None,
                                   "curtidas": 3, "comentarios": None}
    assert all("access_token" not in str(p.url) for p in mt.pedidos)  # token só no cabeçalho


async def test_publicar_instagram_em_duas_etapas(montar, mt):
    mt.rota("POST", f"{V}/IG/media", {"id": "CONT1"})
    mt.rota("POST", f"{V}/IG/media_publish", {"id": "MEDIA9"})
    srv = montar(mt.fabrica)
    assert (await chamar(srv, "meta_publicar", rede="instagram", texto="sem imagem")).erro
    r = await chamar(srv, "meta_publicar", rede="instagram", texto="oi", imagem_url="https://x/a.jpg")
    assert r.dados["executado"] is False and mt.pedidos == []
    r = await chamar(srv, "meta_publicar", rede="instagram", texto="oi", imagem_url="https://x/a.jpg", confirmar=True)
    assert r.dados["id"] == "MEDIA9"
    assert form(mt.pedidos[0]) == {"image_url": "https://x/a.jpg", "caption": "oi"}
    assert form(mt.pedidos[1]) == {"creation_id": "CONT1"}


async def test_publicar_facebook_e_apagar(montar, mt):
    mt.rota("POST", f"{V}/PAG/feed", {"id": "PAG_2"})
    mt.rota("DELETE", f"{V}/PAG_2", {"success": True})
    srv = montar(mt.fabrica)
    r = await chamar(srv, "meta_publicar", rede="facebook", texto="novidade", link="https://l", confirmar=True)
    assert r.dados["id"] == "PAG_2" and form(mt.pedidos[-1]) == {"message": "novidade", "link": "https://l"}
    assert (await chamar(srv, "meta_apagar", post_id="PAG_2")).dados["executado"] is False
    assert (await chamar(srv, "meta_apagar", post_id="PAG_2", confirmar=True)).dados["apagado"] == "PAG_2"


async def test_reel_espera_processar(cfg, cofre, mt):
    estados = iter(["IN_PROGRESS", "IN_PROGRESS", "FINISHED"])
    mt.rota("POST", f"{V}/IG/media", {"id": "CONT2"})
    mt.rota("GET", f"{V}/CONT2", lambda req: {"status_code": next(estados)})
    mt.rota("POST", f"{V}/IG/media_publish", {"id": "REEL1"})
    esperas = []
    srv = montar_meta(cfg, cofre, mt, esperas)
    r = await chamar(srv, "meta_reel", video_url="https://x/v.mp4", legenda="olha", confirmar=True)
    assert r.dados["id"] == "REEL1" and len(esperas) == 2
    assert form(mt.pedidos[0])["media_type"] == "REELS"


async def test_reel_com_erro_e_retomada(cfg, cofre, mt):
    mt.rota("POST", f"{V}/IG/media", {"id": "CONT3"})
    mt.rota("GET", f"{V}/CONT3", {"status_code": "ERROR"})
    srv = montar_meta(cfg, cofre, mt)
    r = await chamar(srv, "meta_reel", video_url="https://x/v.mp4", confirmar=True)
    assert r.erro and "ERROR" in r.texto
    mt.rota("GET", f"{V}/CONT3", {"status_code": "FINISHED"})
    mt.rota("POST", f"{V}/IG/media_publish", {"id": "REEL2"})
    antes = len([p for p in mt.pedidos if p.url.path.endswith("/IG/media")])
    r = await chamar(srv, "meta_reel", container="CONT3", confirmar=True)
    assert r.dados["id"] == "REEL2"
    assert len([p for p in mt.pedidos if p.url.path.endswith("/IG/media")]) == antes  # não reenviou o vídeo


async def test_insights(montar, mt):
    mt.rota("GET", f"{V}/IG/insights", {"data": [{"name": "reach", "values": [{"end_time": "d1", "value": 10}]}]})
    r = await chamar(montar(mt.fabrica), "meta_insights", dias=3)
    assert r.dados["metricas"] == {"reach": [{"data": "d1", "valor": 10}]}
    assert mt.pedidos[0].url.params["metric"] == "reach,profile_views"


async def test_catalogo_atualizar_devolve_antes(montar, mt):
    mt.rota("GET", f"{V}/CAT/products", {"data": [{"retailer_id": "SKU1", "price": "100.00 BRL",
                                                   "availability": "in stock"}]})
    mt.rota("POST", f"{V}/CAT/items_batch", {"handles": ["h1"]})
    srv = montar(mt.fabrica)
    itens = [{"retailer_id": "SKU1", "campos": {"price": "89.90 BRL"}}]
    r = await chamar(srv, "meta_catalogo_atualizar", itens=itens)
    assert r.dados["detalhes"]["antes"] == [{"retailer_id": "SKU1", "campos": {"price": "100.00 BRL"}}]
    r = await chamar(srv, "meta_catalogo_atualizar", itens=itens, confirmar=True)
    assert r.dados["handles"] == ["h1"]
    lote = json.loads(mt.pedidos[-1].content)
    assert lote == {"item_type": "PRODUCT_ITEM", "requests": [{"method": "UPDATE", "data": {"id": "SKU1",
                                                                                          "price": "89.90 BRL"}}]}
    r = await chamar(srv, "meta_catalogo_atualizar", itens=[{"retailer_id": "SKU1", "campos": {"senha": 1}}])
    assert r.erro


async def test_erros(montar, mt, cfg, cofre):
    mt.rota("GET", f"{V}/IG/media", {"error": {"message": "Invalid OAuth access token"}}, status=400)
    srv = montar(mt.fabrica)
    r = await chamar(srv, "meta_posts")
    assert r.erro and "Invalid OAuth" in r.texto and TOKEN not in r.texto
    cfg.meta_instagram = ""
    assert "meta.instagram" in (await chamar(srv, "meta_posts")).texto
