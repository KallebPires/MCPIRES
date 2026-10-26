import calendar
import json
from datetime import datetime, timezone

import pytest

from mcpires.ferramentas.cloudflare import empacotar_site
from tests.conftest import HttpFalso, chamar

pytestmark = pytest.mark.anyio

TOKEN = "cf_token_de_teste_123"
CONTA = "c" * 32
ZONA = {"id": "a" * 32, "name": "exemplo.dev", "status": "active", "plan": {"name": "Free Website"}}
V4 = "/client/v4"


def ok(resultado, **extra):
    return {"success": True, "errors": [], "result": resultado, **extra}


@pytest.fixture
def cf(cofre, cfg):
    cofre.gravar("CLOUDFLARE_API_TOKEN", TOKEN)
    cfg.cloudflare_conta = CONTA
    f = HttpFalso(TOKEN)
    f.rota("GET", f"{V4}/zones", ok([ZONA], result_info={"total_pages": 1}))
    f.rota("GET", f"{V4}/zones/{ZONA['id']}", ok(ZONA))
    return f


def corpo(req):
    return json.loads(req.content)


async def test_inventario(montar, cf):
    cf.rota("GET", f"{V4}/accounts/{CONTA}/workers/scripts", ok([{"id": "site", "modified_on": "x"}]))
    cf.rota("GET", f"{V4}/accounts/{CONTA}/workers/domains",
            ok([{"hostname": "s.exemplo.dev", "service": "site", "id": "d1"}]))
    cf.rota("GET", f"{V4}/accounts/{CONTA}/pages/projects", {"success": False, "errors": [{"message": "sem permissão"}]},
            status=403)
    r = await chamar(montar(cf.fabrica), "cloudflare_inventario")
    assert not r.erro, r.texto
    assert r.dados["zonas"][0] == {"nome": "exemplo.dev", "id": ZONA["id"], "status": "active", "plano": "Free Website"}
    assert r.dados["workers"][0]["nome"] == "site" and r.dados["pages"] == []
    assert r.dados["dominios_de_workers"][0]["hostname"] == "s.exemplo.dev"


async def test_dns_salvar_e_apagar_com_confirmar(montar, cf):
    zid = ZONA["id"]
    cf.rota("POST", f"{V4}/zones/{zid}/dns_records", lambda req: ok({"id": "r1", **corpo(req)}))
    registro = {"id": "r1", "type": "A", "name": "x.exemplo.dev", "content": "1.2.3.4", "proxied": True, "ttl": 1}
    cf.rota("GET", f"{V4}/zones/{zid}/dns_records/r1", ok(registro))
    cf.rota("DELETE", f"{V4}/zones/{zid}/dns_records/r1", ok({"id": "r1"}))
    srv = montar(cf.fabrica)

    r = await chamar(srv, "cloudflare_dns_salvar", zona="exemplo.dev", tipo="a", nome="x", conteudo="1.2.3.4")
    assert r.dados["executado"] is False and ("POST", f"{V4}/zones/{zid}/dns_records") not in cf.metodos()
    r = await chamar(srv, "cloudflare_dns_salvar", zona="exemplo.dev", tipo="a", nome="x", conteudo="1.2.3.4",
                     proxied=True, confirmar=True)
    assert r.dados["id"] == "r1" and corpo(cf.pedidos[-1])["type"] == "A"

    r = await chamar(srv, "cloudflare_dns_apagar", zona=zid, id="r1")
    assert r.dados["executado"] is False and r.dados["detalhes"]["registro"]["conteudo"] == "1.2.3.4"
    r = await chamar(srv, "cloudflare_dns_apagar", zona=zid, id="r1", confirmar=True)
    assert r.dados["apagado"]["nome"] == "x.exemplo.dev"  # dá para recriar com dns_salvar
    assert cf.metodos()[-1] == ("DELETE", f"{V4}/zones/{zid}/dns_records/r1")


def test_empacotar_site(tmp_path):
    (tmp_path / "index.html").write_text("<h1>oi</h1>")
    (tmp_path / "css").mkdir()
    (tmp_path / "css" / "a.css").write_text("body{}")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("segredo")
    codigo = empacotar_site(tmp_path)
    assert '"/index.html"' in codigo and '"/css/a.css"' in codigo and ".git" not in codigo
    assert "text/html; charset=utf-8" in codigo and "export default" in codigo
    (tmp_path / "grande.bin").write_bytes(b"0" * (2 * 1024 * 1024 + 1))
    with pytest.raises(Exception, match="não cabe"):
        empacotar_site(tmp_path)


async def test_publicar_e_despublicar_site(montar, cf, tmp_path):
    (tmp_path / "index.html").write_text("<h1>oi</h1>")
    cf.rota("PUT", f"{V4}/accounts/{CONTA}/workers/scripts/meu-site", ok({"id": "meu-site"}))
    cf.rota("PUT", f"{V4}/accounts/{CONTA}/workers/domains", lambda req: ok({"id": "d9", **corpo(req)}))
    cf.rota("GET", f"{V4}/accounts/{CONTA}/workers/domains",
            ok([{"hostname": "site.exemplo.dev", "service": "meu-site", "id": "d9"},
                {"hostname": "outro.exemplo.dev", "service": "outro", "id": "d8"}]))
    cf.rota("DELETE", f"{V4}/accounts/{CONTA}/workers/domains/d9", ok(None))
    cf.rota("DELETE", f"{V4}/accounts/{CONTA}/workers/scripts/meu-site", ok(None))
    srv = montar(cf.fabrica)

    r = await chamar(srv, "cloudflare_publicar", nome="meu-site", hostname="site.exemplo.dev", pasta=str(tmp_path))
    assert r.dados["executado"] is False and "R$ 0" in r.dados["detalhes"]["custo"]
    assert all(m != "PUT" for m, _ in cf.metodos())

    r = await chamar(srv, "cloudflare_publicar", nome="meu-site", hostname="site.exemplo.dev",
                     pasta=str(tmp_path), confirmar=True)
    assert not r.erro, r.texto
    assert r.dados["url"] == "https://site.exemplo.dev"
    upload = [p for p in cf.pedidos if p.url.path.endswith("/scripts/meu-site")][0]
    assert b'"main_module": "worker.js"' in upload.content and b"export default" in upload.content
    dominio = corpo([p for p in cf.pedidos if p.url.path.endswith("/workers/domains") and p.method == "PUT"][0])
    assert dominio == {"environment": "production", "hostname": "site.exemplo.dev", "service": "meu-site",
                       "zone_id": ZONA["id"]}

    r = await chamar(srv, "cloudflare_despublicar", nome="meu-site")
    assert r.dados["detalhes"]["dominios"] == ["site.exemplo.dev"]
    r = await chamar(srv, "cloudflare_despublicar", nome="meu-site", confirmar=True)
    assert r.dados["dominios_removidos"] == ["site.exemplo.dev"]
    assert ("DELETE", f"{V4}/accounts/{CONTA}/workers/domains/d8") not in cf.metodos()


async def test_publicar_valida(montar, cf, tmp_path):
    srv = montar(cf.fabrica)
    assert (await chamar(srv, "cloudflare_publicar", nome="Ruim_Nome", hostname="a.exemplo.dev",
                         pasta=str(tmp_path))).erro
    assert (await chamar(srv, "cloudflare_publicar", nome="ok", hostname="a.exemplo.dev")).erro
    (tmp_path / "index.html").write_text("x")
    r = await chamar(srv, "cloudflare_publicar", nome="ok", hostname="a.outrodominio.com", pasta=str(tmp_path))
    assert r.erro and "nenhuma zona" in r.texto


async def test_cache_limpar(montar, cf):
    cf.rota("POST", f"{V4}/zones/{ZONA['id']}/purge_cache", ok({"id": "p"}))
    srv = montar(cf.fabrica)
    assert (await chamar(srv, "cloudflare_cache_limpar", zona="exemplo.dev")).erro
    assert (await chamar(srv, "cloudflare_cache_limpar", zona="exemplo.dev", tudo=True)).dados["executado"] is False
    await chamar(srv, "cloudflare_cache_limpar", zona="exemplo.dev", urls=["https://exemplo.dev/a"], confirmar=True)
    assert corpo(cf.pedidos[-1]) == {"files": ["https://exemplo.dev/a"]}


async def test_erros_e_uso(montar, cf):
    def graphql(req):
        q = corpo(req)["query"]
        if "httpRequestsAdaptiveGroups" in q:
            return {"data": {"viewer": {"zones": [{"httpRequestsAdaptiveGroups": [
                {"count": 7, "dimensions": {"clientRequestPath": "/api", "edgeResponseStatus": 502}}]}]}}}
        if "errors" in q:
            return {"data": {"viewer": {"accounts": [{"workersInvocationsAdaptive": [
                {"sum": {"requests": 100, "errors": 3}, "dimensions": {"scriptName": "a"}},
                {"sum": {"requests": 50, "errors": 9}, "dimensions": {"scriptName": "b"}},
                {"sum": {"requests": 10, "errors": 1}, "dimensions": {"scriptName": "a"}}]}]}}}
        hoje = datetime.now(timezone.utc).date().isoformat()
        return {"data": {"viewer": {"accounts": [{"workersInvocationsAdaptive": [
            {"sum": {"requests": 20_000}, "dimensions": {"date": hoje}},
            {"sum": {"requests": 5_000}, "dimensions": {"date": hoje}},
            {"sum": {"requests": 1_000}, "dimensions": {"date": "2000-01-01"}}]}]}}}

    cf.rota("POST", f"{V4}/graphql", graphql)
    cf.rota("GET", f"{V4}/accounts/{CONTA}/subscriptions", ok([{"rate_plan": {"id": "free"}}]))
    srv = montar(cf.fabrica)
    r = await chamar(srv, "cloudflare_erros", zona="exemplo.dev")
    assert not r.erro, r.texto
    assert r.dados["workers"] == [{"worker": "b", "requisicoes": 50, "erros": 9},
                                  {"worker": "a", "requisicoes": 110, "erros": 4}]
    assert r.dados["rotas_5xx"] == [{"rota": "/api", "status": 502, "quantidade": 7}]
    assert corpo([p for p in cf.pedidos if p.url.path.endswith("/graphql")][0])["variables"]["conta"] == CONTA

    r = await chamar(srv, "cloudflare_uso")
    assert r.dados["plano_workers"] == "grátis" and r.dados["workers_hoje"] == 25_000
    assert r.dados["uso_pct_hoje"] == 25.0 and r.dados["workers_mes"] == 26_000
    assert r.dados["custo"] == "R$ 0" and r.dados["zonas_fora_do_plano_gratis"] == []


def _uso(requisicoes_mes):
    hoje = datetime.now(timezone.utc).date().isoformat()
    return {"data": {"viewer": {"accounts": [{"workersInvocationsAdaptive": [
        {"sum": {"requests": requisicoes_mes}, "dimensions": {"date": hoje}}]}]}}}


async def test_uso_acusa_zona_paga(montar, cf):
    cf.rota("GET", f"{V4}/zones", ok([{**ZONA, "plan": {"name": "Pro Website"}}], result_info={"total_pages": 1}))
    cf.rota("GET", f"{V4}/accounts/{CONTA}/subscriptions", ok([]))
    cf.rota("POST", f"{V4}/graphql", _uso(0))
    r = await chamar(montar(cf.fabrica), "cloudflare_uso")
    assert r.dados["zonas_fora_do_plano_gratis"] == ["exemplo.dev"] and "ATENÇÃO" in r.dados["custo"]


async def test_uso_no_workers_paid_projeta_excedente(montar, cf):
    cf.rota("GET", f"{V4}/accounts/{CONTA}/subscriptions",
            ok([{"rate_plan": {"id": "workers_paid"}}, {"rate_plan": {"id": "free"}}]))
    agora = datetime.now(timezone.utc)
    decorrido = (agora - agora.replace(day=1, hour=0, minute=0, second=0, microsecond=0)).total_seconds() / 86400
    dias = calendar.monthrange(agora.year, agora.month)[1]
    usado = int(20_000_000 * max(decorrido, 1 / 24) / dias)  # ritmo de ~20 mi no mês
    cf.rota("POST", f"{V4}/graphql", _uso(usado))
    r = await chamar(montar(cf.fabrica), "cloudflare_uso")
    d = r.dados
    assert d["plano_workers"] == "Workers Paid" and d["planos_da_conta"] == ["free", "workers_paid"]
    assert 19_000_000 < d["projecao_mes"] < 21_000_000
    assert "US$ 5/mês" in d["custo"] and "excedente projetado" in d["custo"] and "COBRADO" in d["observacao"]
    cf.rota("POST", f"{V4}/graphql", _uso(10))
    assert "sem excedente" in (await chamar(montar(cf.fabrica), "cloudflare_uso")).dados["custo"]


async def test_uso_sem_permissao_de_billing(montar, cf):
    cf.rota("GET", f"{V4}/accounts/{CONTA}/subscriptions",
            {"success": False, "errors": [{"code": 9109, "message": "Unauthorized"}]}, status=403)
    cf.rota("POST", f"{V4}/graphql", _uso(5))
    r = await chamar(montar(cf.fabrica), "cloudflare_uso")
    assert r.dados["planos_da_conta"] is None and "Billing: Read" in r.dados["custo"]


async def test_rest_generico(montar, cf):
    cf.rota("PATCH", f"{V4}/zones/{ZONA['id']}/settings/ssl", ok({"value": "strict"}))
    srv = montar(cf.fabrica)
    r = await chamar(srv, "cloudflare_rest", metodo="GET", caminho="/zones")
    assert r.dados["resultado"][0]["name"] == "exemplo.dev"
    r = await chamar(srv, "cloudflare_rest", metodo="PATCH", caminho=f"/zones/{ZONA['id']}/settings/ssl",
                     corpo={"value": "strict"})
    assert r.dados["executado"] is False
    r = await chamar(srv, "cloudflare_rest", metodo="PATCH", caminho=f"/zones/{ZONA['id']}/settings/ssl",
                     corpo={"value": "strict"}, confirmar=True)
    assert r.dados["resultado"] == {"value": "strict"}
    for caminho in (f"/accounts/{CONTA}/subscriptions", f"/zones/{ZONA['id']}/subscription",
                    f"/accounts/{CONTA}/registrar/domains/x.com", f"/accounts/{CONTA}/load_balancers/pools"):
        r = await chamar(srv, "cloudflare_rest", metodo="POST", caminho=caminho, corpo={}, confirmar=True)
        assert r.erro and "cobrança" in r.texto, caminho
    assert (await chamar(srv, "cloudflare_rest", metodo="GET", caminho="https://evil.com/x")).erro


async def test_erros_de_config_e_api(montar, cf, cofre, cfg):
    srv = montar(cf.fabrica)
    r = await chamar(srv, "cloudflare_dns_listar", zona="naoexiste.dev")
    assert r.erro and TOKEN not in r.texto
    cfg.cloudflare_conta = ""
    assert "Account ID" in (await chamar(srv, "cloudflare_inventario")).texto
    cofre.remover("CLOUDFLARE_API_TOKEN")
    assert "CLOUDFLARE_API_TOKEN" in (await chamar(srv, "cloudflare_dns_listar", zona="exemplo.dev")).texto
