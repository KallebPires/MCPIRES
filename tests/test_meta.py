import pytest

from tests.conftest import chamar
from tests.falso_http import HttpFalso

pytestmark = pytest.mark.anyio
TOKEN = "meta_teste"


@pytest.fixture
def meta(cofre, cfg):
    cofre.gravar("META_ACCESS_TOKEN", TOKEN)
    cfg.meta_ig_usuario = "1784"
    return HttpFalso(TOKEN)


async def test_publicar_sem_confirmar_avisa_que_nao_tem_inversa(montar, meta):
    r = await chamar(montar(http=meta.fabrica), "meta_posts", acao="publicar",
                     imagem_url="https://x.com/a.jpg", legenda="Promoção")
    assert r.dados["executado"] is False
    assert "sem inversa" in r.dados["detalhes"]["aviso"]
    assert meta.pedidos == []


async def test_publicar_espera_o_conteiner_e_publica(montar, meta):
    meta.rota("POST", "/v23.0/1784/media", {"id": "c1"})
    meta.rota("GET", "/v23.0/c1", {"status_code": "FINISHED"})
    meta.rota("POST", "/v23.0/1784/media_publish", {"id": "99"})
    meta.rota("GET", "/v23.0/99", {"permalink": "https://instagram.com/p/x"})
    r = await chamar(montar(http=meta.fabrica), "meta_posts", acao="publicar",
                     imagem_url="https://x.com/a.jpg", legenda="Promoção", confirmar=True)
    assert r.dados["id"] == "99" and r.dados["link"].endswith("/p/x")


async def test_imagem_recusada_pelo_instagram_nao_publica(montar, meta):
    meta.rota("POST", "/v23.0/1784/media", {"id": "c1"})
    meta.rota("GET", "/v23.0/c1", {"status_code": "ERROR"})
    r = await chamar(montar(http=meta.fabrica), "meta_posts", acao="publicar",
                     imagem_url="https://x.com/a.jpg", confirmar=True)
    assert r.erro and "nada foi publicado" in r.texto
    assert not any(p.url.path.endswith("media_publish") for p in meta.pedidos)


async def test_legenda_acima_do_limite_e_recusada(montar, meta):
    r = await chamar(montar(http=meta.fabrica), "meta_posts", acao="publicar",
                     imagem_url="https://x.com/a.jpg", legenda="x" * 2201)
    assert r.erro and "2.200" in r.texto


async def test_listar_e_insights(montar, meta):
    meta.rota("GET", "/v23.0/1784/media", {"data": [{"id": "5", "media_type": "IMAGE", "like_count": 3, "caption": "oi"}]})
    meta.rota("GET", "/v23.0/5/insights", {"data": [{"name": "reach", "values": [{"value": 120}]}]})
    srv = montar(http=meta.fabrica)
    assert (await chamar(srv, "meta_posts")).dados["posts"][0]["curtidas"] == 3
    assert (await chamar(srv, "meta_insights", media_id="5")).dados["metricas"] == {"reach": 120}


async def test_sem_conta_instagram_configurada(montar, cofre):
    cofre.gravar("META_ACCESS_TOKEN", TOKEN)
    r = await chamar(montar(http=HttpFalso(TOKEN).fabrica), "meta_posts")
    assert r.erro and "meta.ig_usuario" in r.texto
