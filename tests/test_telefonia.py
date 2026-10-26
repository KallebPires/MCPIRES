import base64
from urllib.parse import parse_qs

import httpx2
import pytest

from tests.conftest import chamar

pytestmark = pytest.mark.anyio

SID, TOKEN = "AC" + "1" * 32, "auth-token-twilio-123"
CONTA = f"/2010-04-01/Accounts/{SID}"


class Twilio:
    def __init__(self):
        self.pedidos, self.rotas = [], {}

    def rota(self, metodo, caminho, corpo, status=200):
        self.rotas[(metodo, caminho)] = (status, corpo)

    def __call__(self, req):
        self.pedidos.append(req)
        esperado = "Basic " + base64.b64encode(f"{SID}:{TOKEN}".encode()).decode()
        assert req.headers["authorization"] == esperado
        status, corpo = self.rotas.get((req.method, req.url.path), (404, {"message": "não achei"}))
        return httpx2.Response(status, json=corpo)

    def fabrica(self, **kw):
        return httpx2.AsyncClient(transport=httpx2.MockTransport(self), **kw)


@pytest.fixture
def tw(cofre):
    cofre.gravar("TWILIO_ACCOUNT_SID", SID)
    cofre.gravar("TWILIO_AUTH_TOKEN", TOKEN)
    t = Twilio()
    t.rota("GET", "/v2/PhoneNumbers/Countries/BR", {"phone_number_prices": [
        {"number_type": "local", "base_price": "6.00", "current_price": "6.00"},
        {"number_type": "mobile", "current_price": "10.00"}]})
    t.rota("GET", f"{CONTA}/IncomingPhoneNumbers/PN1.json",
           {"sid": "PN1", "phone_number": "+551130000000", "voice_url": "https://antes"})
    return t


async def test_buscar_mostra_preco(montar, tw):
    tw.rota("GET", f"{CONTA}/AvailablePhoneNumbers/BR/Local.json", {"available_phone_numbers": [
        {"phone_number": "+551130000000", "locality": "São Paulo", "address_requirements": "local"}]})
    r = await chamar(montar(tw.fabrica), "tel_buscar", ddd="11")
    assert r.dados["preco_mensal_usd"] == 6.0 and r.dados["numeros"][0]["numero"] == "+551130000000"
    assert tw.pedidos[0].url.params["AreaCode"] == "11"


async def test_comprar_bloqueado_por_custo_zero(montar, tw, cfg):
    tw.rota("POST", f"{CONTA}/IncomingPhoneNumbers.json", {"sid": "PN9", "phone_number": "+551130000000"})
    srv = montar(tw.fabrica)
    r = await chamar(srv, "tel_comprar", numero="+551130000000", confirmar=True)
    assert r.erro and "custo zero" in r.texto and "6.0" in r.texto
    cfg.telefonia_permitir_gasto = True  # ligou o gasto, mas teto 0
    r = await chamar(srv, "tel_comprar", numero="+551130000000", confirmar=True)
    assert r.erro and "teto" in r.texto
    cfg.telefonia_teto_mensal_usd = 8
    assert (await chamar(srv, "tel_comprar", numero="+551130000000")).dados["executado"] is False
    r = await chamar(srv, "tel_comprar", numero="+551130000000", endereco_sid="AD1", confirmar=True)
    assert r.dados["sid"] == "PN9"
    assert parse_qs(tw.pedidos[-1].content.decode()) == {"PhoneNumber": ["+551130000000"], "AddressSid": ["AD1"]}
    assert not any(p.method == "POST" for p in tw.pedidos[:-1])


async def test_configurar_listar_soltar(montar, tw):
    tw.rota("POST", f"{CONTA}/IncomingPhoneNumbers/PN1.json",
            {"sid": "PN1", "phone_number": "+551130000000", "voice_url": "https://novo"})
    tw.rota("DELETE", f"{CONTA}/IncomingPhoneNumbers/PN1.json", {})
    tw.rota("GET", f"{CONTA}/IncomingPhoneNumbers.json", {"incoming_phone_numbers": [{"sid": "PN1"}]})
    srv = montar(tw.fabrica)
    assert (await chamar(srv, "tel_numeros")).dados["numeros"][0]["sid"] == "PN1"
    r = await chamar(srv, "tel_configurar", sid="PN1", voz_url="https://novo")
    assert r.dados["detalhes"]["atual"]["voz_url"] == "https://antes"
    r = await chamar(srv, "tel_configurar", sid="PN1", voz_url="https://novo", confirmar=True)
    assert r.dados["voz_url"] == "https://novo" and r.dados["anterior"]["voz_url"] == "https://antes"
    assert (await chamar(srv, "tel_soltar", sid="PN1")).dados["executado"] is False
    assert (await chamar(srv, "tel_soltar", sid="PN1", confirmar=True)).dados["solto"] == "+551130000000"


async def test_regulatorio(montar, tw):
    tw.rota("GET", "/v2/RegulatoryCompliance/Regulations", {"results": [{
        "friendly_name": "Brazil Local Business", "sid": "RN1",
        "requirements": {"end_user": [{"name": "Business"}],
                         "supporting_document": [[{"name": "CNPJ"}, {"name": "Contrato social"}],
                                                 [{"name": "Comprovante de endereço"}]]}}]})
    r = await chamar(montar(tw.fabrica), "tel_regulatorio")
    assert r.dados["regras"][0]["documentos"] == ["CNPJ", "Contrato social", "Comprovante de endereço"]


async def test_sem_credencial(montar, tw, cofre):
    cofre.remover("TWILIO_AUTH_TOKEN")
    r = await chamar(montar(tw.fabrica), "tel_numeros")
    assert r.erro and "TWILIO_AUTH_TOKEN" in r.texto
