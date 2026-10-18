import json

import httpx2
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from tests.conftest import chamar

pytestmark = pytest.mark.anyio


@pytest.fixture
def sa(cofre):
    # Chave gerada na hora: nenhuma credencial real no repositório.
    chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = chave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                              serialization.NoEncryption()).decode()
    cofre.gravar("GOOGLE_SERVICE_ACCOUNT_JSON", json.dumps({
        "client_email": "robo@proj.iam.gserviceaccount.com", "private_key": pem,
        "token_uri": "https://oauth2.googleapis.com/token"}))
    return chave


class GoogleFalso:
    def __init__(self):
        self.pedidos = []
        self.trocas_de_token = 0

    def __call__(self, req):
        self.pedidos.append(req)
        if req.url.host == "oauth2.googleapis.com":
            self.trocas_de_token += 1
            assert b"jwt-bearer" in req.content
            return httpx2.Response(200, json={"access_token": "ya29.teste", "expires_in": 3600})
        assert req.headers["authorization"] == "Bearer ya29.teste"
        p = req.url.raw_path.decode()
        if p.endswith("/searchAnalytics/query"):
            corpo = json.loads(req.content)
            if "dimensions" in corpo:
                return httpx2.Response(200, json={"rows": [{"keys": ["https://x.com.br/"], "clicks": 7, "impressions": 90}]})
            return httpx2.Response(200, json={"rows": [{"clicks": 12, "impressions": 300, "ctr": 0.04, "position": 8.26}]})
        if "urlInspection" in str(req.url):
            return httpx2.Response(200, json={"inspectionResult": {"indexStatusResult": {"verdict": "PASS", "coverageState": "Submitted and indexed"}}})
        if p.endswith("/sitemaps") and req.method == "GET":
            return httpx2.Response(200, json={"sitemap": [{"path": "https://x.com.br/sitemap.xml"}]})
        if "/sitemaps/" in p and req.method in ("PUT", "DELETE"):
            return httpx2.Response(204)
        return httpx2.Response(404, json={"error": {"message": "rota falsa ausente"}})

    def fabrica(self, **kw):
        return httpx2.AsyncClient(transport=httpx2.MockTransport(self), **kw)


async def test_estado_soma_totais_e_lista_paginas(montar, sa):
    g = GoogleFalso()
    r = await chamar(montar(http=g.fabrica), "search_console_estado", site="sc-domain:x.com.br")
    assert r.dados["cliques"] == 12 and r.dados["ctr"] == 4.0 and r.dados["posicao_media"] == 8.3
    assert r.dados["paginas"][0]["cliques"] == 7
    # site vai codificado inteiro no caminho
    assert "sc-domain%3Ax.com.br" in g.pedidos[1].url.raw_path.decode()


async def test_token_de_acesso_e_reaproveitado_entre_chamadas(montar, sa):
    g = GoogleFalso()
    srv = montar(http=g.fabrica)
    await chamar(srv, "search_console_inspecionar", site="sc-domain:x.com.br", url="https://x.com.br/")
    await chamar(srv, "search_console_sitemap", site="sc-domain:x.com.br")
    assert g.trocas_de_token == 1


async def test_enviar_sitemap_exige_confirmar(montar, sa):
    g = GoogleFalso()
    r = await chamar(montar(http=g.fabrica), "search_console_sitemap", site="sc-domain:x.com.br",
                     acao="enviar", sitemap="https://x.com.br/sitemap.xml")
    assert r.dados["executado"] is False and g.pedidos == []
    r = await chamar(montar(http=g.fabrica), "search_console_sitemap", site="sc-domain:x.com.br",
                     acao="enviar", sitemap="https://x.com.br/sitemap.xml", confirmar=True)
    assert r.dados["executado"] is True and g.pedidos[-1].method == "PUT"


async def test_site_em_formato_errado_e_recusado(montar, sa):
    r = await chamar(montar(http=GoogleFalso().fabrica), "search_console_estado", site="x.com.br")
    assert r.erro and "sc-domain:" in r.texto


async def test_segredo_que_nao_e_conta_de_servico_e_recusado(montar, cofre):
    cofre.gravar("GOOGLE_SERVICE_ACCOUNT_JSON", "nao-e-json")
    r = await chamar(montar(http=GoogleFalso().fabrica), "search_console_sites")
    assert r.erro and "conta de serviço" in r.texto
