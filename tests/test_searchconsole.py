import json
from urllib.parse import parse_qs

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from tests.conftest import HttpFalso, chamar

pytestmark = pytest.mark.anyio

TOKEN = "ya29.token-google-de-teste"
SITE = "sc-domain:exemplo.dev"
SITE_URL = "sc-domain:exemplo.dev"  # o falso compara o caminho já decodificado


@pytest.fixture(scope="module")
def chave_rsa():
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                          serialization.NoEncryption()).decode()
    return k, pem


@pytest.fixture
def g(cofre, cfg, chave_rsa):
    _, pem = chave_rsa
    cofre.gravar("GOOGLE_SA_JSON", json.dumps({
        "type": "service_account", "client_email": "mcp@proj.iam.gserviceaccount.com",
        "private_key": pem, "private_key_id": "kid1", "token_uri": "https://oauth2.googleapis.com/token"}))
    f = HttpFalso(TOKEN)
    f.trocas = []

    def troca(req):
        f.trocas.append(parse_qs(req.content.decode()))
        return {"access_token": TOKEN, "expires_in": 3600}

    f.rota("POST", "/token", troca)
    original = f.__call__

    def chamar_sem_token_na_troca(req):
        if req.url.path == "/token":
            f.pedidos.append(req)
            return f.httpx2.Response(200, json=troca(req))
        return original(req)

    f.__call__ = chamar_sem_token_na_troca
    return f


def fab(f):
    import httpx2
    return lambda **kw: httpx2.AsyncClient(transport=httpx2.MockTransport(f.__call__), **kw)


async def test_jwt_assinado_e_token_em_cache(montar, g, chave_rsa):
    k, _ = chave_rsa
    g.rota("GET", "/webmasters/v3/sites", {"siteEntry": [{"siteUrl": SITE, "permissionLevel": "siteOwner"}]})
    srv = montar(fab(g))
    r = await chamar(srv, "sc_sites")
    assert r.dados["sites"] == [{"site": SITE, "permissao": "siteOwner"}]
    assert r.dados["conta_de_servico"] == "mcp@proj.iam.gserviceaccount.com"
    afirmacao = g.trocas[0]["assertion"][0]
    claims = jwt.decode(afirmacao, k.public_key(), algorithms=["RS256"], audience="https://oauth2.googleapis.com/token")
    assert claims["iss"] == "mcp@proj.iam.gserviceaccount.com" and "webmasters" in claims["scope"]
    assert g.trocas[0]["grant_type"] == ["urn:ietf:params:oauth:grant-type:jwt-bearer"]
    await chamar(srv, "sc_sites")
    assert len(g.trocas) == 1  # token reaproveitado


async def test_estado_do_site(montar, g):
    def consulta(req):
        corpo = json.loads(req.content)
        if corpo.get("dimensions") == ["page"]:
            return {"rows": [{"keys": ["https://exemplo.dev/a"], "clicks": 5, "impressions": 50}]}
        return {"rows": [{"clicks": 10, "impressions": 200, "ctr": 0.05, "position": 7.34}]}

    g.rota("POST", f"/webmasters/v3/sites/{SITE_URL}/searchAnalytics/query", consulta)
    g.rota("GET", f"/webmasters/v3/sites/{SITE_URL}/sitemaps",
           {"sitemap": [{"path": "https://exemplo.dev/sitemap.xml", "errors": "0", "isPending": False}]})
    r = await chamar(montar(fab(g)), "sc_estado", site=SITE)
    assert not r.erro, r.texto
    assert r.dados["cliques"] == 10 and r.dados["ctr"] == 5.0 and r.dados["posicao_media"] == 7.3
    assert r.dados["paginas_top"][0]["pagina"] == "https://exemplo.dev/a"
    assert r.dados["sitemaps"][0]["caminho"].endswith("sitemap.xml")


async def test_inspecionar(montar, g):
    g.rota("POST", "/v1/urlInspection/index:inspect", {"inspectionResult": {
        "indexStatusResult": {"verdict": "PASS", "coverageState": "Submitted and indexed",
                              "lastCrawlTime": "2026-10-20T00:00:00Z"},
        "mobileUsabilityResult": {"verdict": "PASS"}}})
    r = await chamar(montar(fab(g)), "sc_inspecionar", url="https://exemplo.dev/a", site=SITE)
    assert r.dados["veredito"] == "PASS" and r.dados["mobile"] == "PASS"
    assert json.loads(g.pedidos[-1].content) == {"inspectionUrl": "https://exemplo.dev/a", "siteUrl": SITE}


async def test_sitemap_enviar_e_remover(montar, g):
    caminho = f"/webmasters/v3/sites/{SITE_URL}/sitemaps/https://exemplo.dev/sitemap.xml"
    g.rota("PUT", caminho, {})
    g.rota("DELETE", caminho, {})
    srv = montar(fab(g))
    assert (await chamar(srv, "sc_sitemap_enviar", site=SITE, sitemap="https://exemplo.dev/sitemap.xml")
            ).dados["executado"] is False
    r = await chamar(srv, "sc_sitemap_enviar", site=SITE, sitemap="https://exemplo.dev/sitemap.xml", confirmar=True)
    assert r.dados["executado"] and g.pedidos[-1].method == "PUT"
    # no fio vai codificado, como o Google exige
    assert b"sc-domain%3Aexemplo.dev/sitemaps/https%3A%2F%2Fexemplo.dev%2Fsitemap.xml" in g.pedidos[-1].url.raw_path
    await chamar(srv, "sc_sitemap_remover", site=SITE, sitemap="https://exemplo.dev/sitemap.xml", confirmar=True)
    assert g.pedidos[-1].method == "DELETE"


async def test_verificar_dominio_cria_txt_e_propriedade(montar, g, cofre, cfg):
    cofre.gravar("CLOUDFLARE_API_TOKEN", TOKEN)  # o falso confere um token só
    zid = "z" * 32
    g.rota("POST", "/siteVerification/v1/token", {"token": "google-site-verification=abc"})
    g.rota("GET", "/client/v4/zones", {"success": True, "result": [{"id": zid, "name": "exemplo.dev"}]})
    g.rota("GET", f"/client/v4/zones/{zid}/dns_records", {"success": True, "result": []})
    g.rota("POST", f"/client/v4/zones/{zid}/dns_records", {"success": True, "result": {"id": "t1"}})
    g.rota("POST", "/siteVerification/v1/webResource", {"id": "dns://exemplo.dev"})
    g.rota("PUT", f"/webmasters/v3/sites/{SITE_URL}", {})
    srv = montar(fab(g))

    r = await chamar(srv, "sc_verificar_dominio", dominio="exemplo.dev")
    assert r.dados["executado"] is False
    assert r.dados["detalhes"]["dns"]["conteudo"] == "google-site-verification=abc"
    assert ("POST", f"/client/v4/zones/{zid}/dns_records") not in [(p.method, p.url.path) for p in g.pedidos]

    r = await chamar(srv, "sc_verificar_dominio", dominio="exemplo.dev", confirmar=True)
    assert r.dados["verificado"] is True and r.dados["txt_criado"] is True
    txt = [p for p in g.pedidos if p.method == "POST" and p.url.path.endswith("/dns_records")][0]
    assert json.loads(txt.content)["content"] == "google-site-verification=abc"
    assert g.pedidos[-1].method == "PUT"  # propriedade adicionada


async def test_verificar_sem_propagar_e_idempotente(montar, g, cofre):
    cofre.gravar("CLOUDFLARE_API_TOKEN", TOKEN)
    zid = "z" * 32
    g.rota("POST", "/siteVerification/v1/token", {"token": "google-site-verification=abc"})
    g.rota("GET", "/client/v4/zones", {"success": True, "result": [{"id": zid, "name": "exemplo.dev"}]})
    g.rota("GET", f"/client/v4/zones/{zid}/dns_records",
           {"success": True, "result": [{"content": '"google-site-verification=abc"'}]})
    g.rota("POST", "/siteVerification/v1/webResource", {"error": {"message": "not found"}}, status=400)
    r = await chamar(montar(fab(g)), "sc_verificar_dominio", dominio="exemplo.dev", confirmar=True)
    assert r.dados["executado"] is False and r.dados["txt_criado"] is False and "de novo" in r.dados["motivo"]


async def test_sem_chave_ou_chave_errada(montar, g, cofre):
    srv = montar(fab(g))
    cofre.gravar("GOOGLE_SA_JSON", json.dumps({"type": "authorized_user"}))
    assert "conta de serviço" in (await chamar(srv, "sc_sites")).texto
    cofre.remover("GOOGLE_SA_JSON")
    assert "GOOGLE_SA_JSON" in (await chamar(srv, "sc_sites")).texto
