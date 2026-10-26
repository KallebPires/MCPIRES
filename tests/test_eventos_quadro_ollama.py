import asyncio
import json

import httpx2
import pytest

from tests.conftest import chamar

pytestmark = pytest.mark.anyio


# ------------------------------------------------------------ Ticketmaster

EVENTO = {"id": "E1", "name": "Show X", "url": "https://tm/e1",
          "dates": {"start": {"localDate": "2026-12-01", "localTime": "21:00:00"}, "status": {"code": "onsale"}},
          "priceRanges": [{"type": "standard", "currency": "BRL", "min": 150, "max": 600}],
          "_embedded": {"venues": [{"name": "Allianz", "city": {"name": "São Paulo"}, "country": {"countryCode": "BR"}}]}}


@pytest.fixture
def tm(cofre):
    cofre.gravar("TICKETMASTER_KEY", "chave-tm-123456")
    pedidos = []

    def api(req):
        pedidos.append(req)
        assert req.url.params["apikey"] == "chave-tm-123456"
        if req.url.path.endswith("/events.json"):
            return httpx2.Response(200, json={"_embedded": {"events": [EVENTO]}, "page": {"totalElements": 1}})
        if req.url.path.endswith("/events/E1.json"):
            return httpx2.Response(200, json={**EVENTO, "pleaseNote": "proibido mochila"})
        return httpx2.Response(401, json={"fault": {"faultstring": "Invalid ApiKey chave-tm-123456"}})

    return pedidos, lambda **kw: httpx2.AsyncClient(transport=httpx2.MockTransport(api), **kw)


async def test_eventos(montar, tm):
    pedidos, fab = tm
    srv = montar(fab)
    r = await chamar(srv, "eventos_buscar", termo="show", pais="br", desde="2026-11-01", ate="2026-12-31")
    e = r.dados["eventos"][0]
    assert e["precos"] == [{"tipo": "standard", "moeda": "BRL", "min": 150, "max": 600}]
    assert e["local"][0]["cidade"] == "São Paulo" and e["link_ingressos"] == "https://tm/e1"
    p = pedidos[0].url.params
    assert p["countryCode"] == "BR" and p["startDateTime"] == "2026-11-01T00:00:00Z"
    r = await chamar(srv, "evento_detalhes", id="E1")
    assert r.dados["aviso"] == "proibido mochila"
    r = await chamar(srv, "evento_detalhes", id="ruim")
    assert r.erro and "chave-tm-123456" not in r.texto


# ------------------------------------------------------------ quadro

async def test_quadro_ciclo_completo(montar, cfg):
    srv = montar()
    a = (await chamar(srv, "quadro_criar", titulo="Subir Oracle", prioridade=2)).dados
    b = (await chamar(srv, "quadro_criar", titulo="Criar token Cloudflare")).dados
    assert a["coluna"] == "a_fazer"
    r = await chamar(srv, "quadro_mover", id=a["id"], coluna="fazendo")
    assert r.dados["coluna"] == "fazendo" and r.dados["historico"][-1]["de"] == "a_fazer"
    assert (await chamar(srv, "quadro_mover", id=a["id"], coluna="inexistente")).erro
    await chamar(srv, "quadro_editar", id=b["id"], prioridade=5)
    r = await chamar(srv, "quadro_listar")
    assert [t["titulo"] for t in r.dados["colunas"]["a_fazer"]] == ["Criar token Cloudflare"]
    assert [t["titulo"] for t in r.dados["colunas"]["fazendo"]] == ["Subir Oracle"]
    assert (await chamar(srv, "quadro_listar", busca="cloud")).dados["total"] == 1
    r = await chamar(srv, "quadro_apagar", id=b["id"])
    assert r.dados["apagada"]["titulo"] == "Criar token Cloudflare"
    assert (await chamar(srv, "quadro_apagar", id=b["id"])).erro
    assert cfg.quadro.exists()


# ------------------------------------------------------------ Ollama

class OllamaFalso:
    def __init__(self):
        self.liberar = asyncio.Event()
        self.corpos = []

    async def __call__(self, req):
        if req.url.path == "/api/tags":
            return httpx2.Response(200, json={"models": [{"name": "qwen2.5:7b", "size": 4_700_000_000}]})
        corpo = json.loads(req.content)
        self.corpos.append(corpo)
        if corpo["model"] == "lento":
            await self.liberar.wait()
        if corpo["model"] == "inexistente":
            return httpx2.Response(404, json={"error": "model not found"})
        return httpx2.Response(200, json={"response": "resposta: " + corpo["prompt"], "eval_count": 12})

    def fabrica(self, **kw):
        return httpx2.AsyncClient(transport=httpx2.MockTransport(self), **kw)


async def esperar_status(srv, id, alvo):
    for _ in range(100):
        r = await chamar(srv, "ollama_status", id=id)
        if r.dados["status"] == alvo:
            return r
        await asyncio.sleep(0.02)
    raise AssertionError(f"status não chegou em {alvo}: {r.dados}")


async def test_ollama_disparar_e_acompanhar(montar, cfg):
    ol = OllamaFalso()
    srv = montar(ol.fabrica)
    assert (await chamar(srv, "ollama_modelos")).dados["modelos"][0]["nome"] == "qwen2.5:7b"
    r = await chamar(srv, "ollama_disparar", modelo="qwen2.5:7b", prompt="oi", sistema="seja breve",
                     opcoes={"temperature": 0})
    id = r.dados["id"]
    r = await esperar_status(srv, id, "concluida")
    assert r.dados["resposta"] == "resposta: oi" and r.dados["tokens"] == 12
    assert ol.corpos[0] == {"model": "qwen2.5:7b", "prompt": "oi", "stream": False, "system": "seja breve",
                            "options": {"temperature": 0}}
    id2 = (await chamar(srv, "ollama_disparar", modelo="inexistente", prompt="x")).dados["id"]
    r = await esperar_status(srv, id2, "erro")
    assert "404" in r.dados["erro"]
    assert len((await chamar(srv, "ollama_tarefas")).dados["tarefas"]) == 2


async def test_ollama_cancelar_limite_e_interrompida(montar, cfg):
    ol = OllamaFalso()
    cfg.ollama_max_simultaneas = 1
    srv = montar(ol.fabrica)
    id = (await chamar(srv, "ollama_disparar", modelo="lento", prompt="demora")).dados["id"]
    await esperar_status(srv, id, "rodando")
    assert "máximo" in (await chamar(srv, "ollama_disparar", modelo="lento", prompt="outra")).texto
    assert (await chamar(srv, "ollama_cancelar", id=id)).dados["status"] == "cancelada"
    await esperar_status(srv, id, "cancelada")
    # servidor "reiniciado" no meio de uma tarefa
    id3 = (await chamar(srv, "ollama_disparar", modelo="lento", prompt="vai cair")).dados["id"]
    await esperar_status(srv, id3, "rodando")
    srv2 = montar(ol.fabrica)
    assert (await chamar(srv2, "ollama_status", id=id3)).dados["status"] == "interrompida"
    ol.liberar.set()


async def test_ollama_fora_do_ar(montar, cfg):
    def recusa(req):
        raise httpx2.ConnectError("recusado")
    fab = lambda **kw: httpx2.AsyncClient(transport=httpx2.MockTransport(recusa), **kw)  # noqa: E731
    r = await chamar(montar(fab), "ollama_modelos")
    assert r.erro and "fora do ar" in r.texto
