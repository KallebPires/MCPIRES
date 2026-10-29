import base64
import json

import pytest
from mcp import Client

from tests.conftest import chamar
from tests.falso_http import HttpFalso

pytestmark = pytest.mark.anyio
CHAVE = "evo_teste"
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\nfalso").decode()


@pytest.fixture
def evo(cofre, cfg):
    cofre.gravar("EVOLUTION_API_KEY", CHAVE)
    cfg.whatsapp_instancia = "kalleb"
    # A Evolution autentica por cabeçalho "apikey", não Bearer: token=None desliga a
    # conferência de Bearer do falso e os testes conferem o apikey à parte.
    return HttpFalso(None)


def corpo(req):
    return json.loads(req.content or b"{}")


async def test_chave_vai_no_cabecalho_apikey_e_nunca_como_bearer(montar, evo):
    evo.rota("GET", "/instance/fetchInstances", [{"name": "kalleb", "connectionStatus": "open",
                                                  "ownerJid": "5521999998888@s.whatsapp.net"}])
    r = await chamar(montar(http=evo.fabrica), "whatsapp_instancias")
    assert r.dados["instancias"] == [{"nome": "kalleb", "estado": "open", "numero": "5521999998888", "perfil": None}]
    assert evo.pedidos[0].headers["apikey"] == CHAVE
    assert "authorization" not in evo.pedidos[0].headers


async def test_enviar_sem_confirmar_nao_manda_nada(montar, evo):
    r = await chamar(montar(http=evo.fabrica), "whatsapp_enviar", numero="5521999998888", texto="oi")
    assert r.dados["executado"] is False and evo.pedidos == []


async def test_enviar_devolve_a_id_que_a_inversa_precisa(montar, evo):
    evo.rota("POST", "/message/sendText/kalleb",
             {"key": {"id": "ABC", "remoteJid": "5521999998888@s.whatsapp.net"}, "status": "PENDING"})
    r = await chamar(montar(http=evo.fabrica), "whatsapp_enviar", numero="+55 (21) 99999-8888", texto="oi",
                     confirmar=True)
    assert corpo(evo.pedidos[0]) == {"number": "5521999998888", "text": "oi"}
    assert r.dados["id"] == "ABC" and "whatsapp_apagar_mensagem" in r.dados["inversa"]


async def test_apagar_mensagem_desfaz_o_envio_para_todos(montar, evo):
    evo.rota("DELETE", "/chat/deleteMessageForEveryone/kalleb", {"status": "ok"})
    r = await chamar(montar(http=evo.fabrica), "whatsapp_apagar_mensagem", numero="5521999998888",
                     mensagem_id="ABC", confirmar=True)
    assert r.dados["apagada"] == "ABC"
    assert corpo(evo.pedidos[0]) == {"id": "ABC", "remoteJid": "5521999998888@s.whatsapp.net", "fromMe": True}


async def test_numero_curto_e_recusado_para_nao_cair_em_outra_pessoa(montar, evo):
    r = await chamar(montar(http=evo.fabrica), "whatsapp_enviar", numero="99998888", texto="oi", confirmar=True)
    assert r.erro and "número inválido" in r.texto and evo.pedidos == []


async def test_midia_so_por_https_publico(montar, evo):
    r = await chamar(montar(http=evo.fabrica), "whatsapp_enviar", numero="5521999998888",
                     midia_url="http://10.0.0.1/a.jpg", confirmar=True)
    assert r.erro and "https" in r.texto and evo.pedidos == []


async def test_enviar_midia_para_grupo(montar, evo):
    evo.rota("POST", "/message/sendMedia/kalleb", {"key": {"id": "M1", "remoteJid": "123@g.us"}})
    r = await chamar(montar(http=evo.fabrica), "whatsapp_enviar", numero="123@g.us", texto="legenda",
                     midia_url="https://x.com/a.pdf", tipo_midia="document", nome_arquivo="a.pdf", confirmar=True)
    assert r.dados["id"] == "M1"
    assert corpo(evo.pedidos[0]) == {"number": "123@g.us", "mediatype": "document", "media": "https://x.com/a.pdf",
                                     "caption": "legenda", "fileName": "a.pdf"}


async def test_conectar_devolve_o_qr_como_imagem(montar, evo):
    evo.rota("GET", "/instance/connect/kalleb", {"base64": f"data:image/png;base64,{PNG}", "pairingCode": None})
    async with Client(montar(http=evo.fabrica)) as c:
        r = await c.call_tool("whatsapp_conectar", {})
    tipos = [b.type for b in r.content]
    assert tipos == ["text", "image"] and base64.b64decode(r.content[1].data).startswith(b"\x89PNG")


async def test_instancia_ja_conectada_nao_gera_qr(montar, evo):
    evo.rota("GET", "/instance/connect/kalleb", {"instance": {"instanceName": "kalleb", "state": "open"}})
    async with Client(montar(http=evo.fabrica)) as c:
        r = await c.call_tool("whatsapp_conectar", {})
    assert [b.type for b in r.content] == ["text"] and "já está conectada" in r.content[0].text


async def test_apagar_instancia_sem_confirmar_so_mostra_a_inversa(montar, evo):
    r = await chamar(montar(http=evo.fabrica), "whatsapp_instancias", acao="apagar")
    assert r.dados["executado"] is False and "criar" in r.dados["detalhes"]["inversa"] and evo.pedidos == []


async def test_criar_e_apagar_instancia_sao_inversas(montar, evo):
    evo.rota("POST", "/instance/create", {"instance": {"instanceName": "loja", "status": "created"}})
    evo.rota("DELETE", "/instance/delete/loja", {"status": "SUCCESS"})
    srv = montar(http=evo.fabrica)
    assert (await chamar(srv, "whatsapp_instancias", acao="criar", instancia="loja", confirmar=True)).dados["executado"]
    assert (await chamar(srv, "whatsapp_instancias", acao="apagar", instancia="loja", confirmar=True)).dados["executado"]
    assert corpo(evo.pedidos[0])["integration"] == "WHATSAPP-BAILEYS"


async def test_nome_de_instancia_com_barra_nao_vira_caminho_da_api(montar, evo):
    r = await chamar(montar(http=evo.fabrica), "whatsapp_instancias", acao="estado", instancia="../admin")
    assert r.erro and evo.pedidos == []


async def test_mensagens_extrai_texto_de_cada_tipo(montar, evo):
    evo.rota("POST", "/chat/findMessages/kalleb", {"messages": {"total": 3, "records": [
        {"key": {"id": "1", "fromMe": False}, "pushName": "Ana", "message": {"conversation": "oi"}},
        {"key": {"id": "2", "fromMe": True}, "message": {"extendedTextMessage": {"text": "olá"}}},
        {"key": {"id": "3", "fromMe": False}, "message": {"imageMessage": {"caption": "foto"}}},
    ]}})
    r = await chamar(montar(http=evo.fabrica), "whatsapp_mensagens", numero="5521999998888", limite=3)
    assert [m["texto"] for m in r.dados["mensagens"]] == ["oi", "olá", "[image] foto"]
    assert corpo(evo.pedidos[0])["where"] == {"key": {"remoteJid": "5521999998888@s.whatsapp.net"}}


async def test_conversas_grupos_e_verificar(montar, evo):
    evo.rota("POST", "/chat/findChats/kalleb", [
        {"remoteJid": "a@s.whatsapp.net", "pushName": "A", "updatedAt": "2026-10-01"},
        {"remoteJid": "g@g.us", "name": "Grupo", "updatedAt": "2026-10-29"}])
    evo.rota("GET", "/group/fetchAllGroups/kalleb", [{"id": "g@g.us", "subject": "Grupo", "size": 5}])
    evo.rota("POST", "/chat/whatsappNumbers/kalleb", [{"number": "5521999998888", "exists": True, "jid": "x"}])
    srv = montar(http=evo.fabrica)
    conversas = (await chamar(srv, "whatsapp_conversas")).dados["conversas"]
    assert conversas[0]["jid"] == "g@g.us" and conversas[0]["grupo"] is True
    assert (await chamar(srv, "whatsapp_grupos")).dados["grupos"][0]["participantes"] == 5
    assert (await chamar(srv, "whatsapp_verificar", numeros=["5521999998888"])).dados["numeros"][0]["tem_whatsapp"]


async def test_erro_da_evolution_chega_legivel_sem_a_chave(montar, evo):
    evo.rota("POST", "/message/sendText/kalleb",
             {"status": 400, "response": {"message": [{"exists": False, "number": "5521999998888"}]}}, status=400)
    r = await chamar(montar(http=evo.fabrica), "whatsapp_enviar", numero="5521999998888", texto="oi", confirmar=True)
    assert r.erro and "400" in r.texto and "exists" in r.texto and CHAVE not in r.texto


async def test_sem_chave_no_cofre_diz_como_gravar(montar, cfg):
    cfg.whatsapp_instancia = "kalleb"
    r = await chamar(montar(http=HttpFalso(None).fabrica), "whatsapp_conversas")
    assert r.erro and "mcpires segredo gravar EVOLUTION_API_KEY" in r.texto


async def test_sem_instancia_configurada_pede_uma(montar, cofre):
    cofre.gravar("EVOLUTION_API_KEY", CHAVE)
    r = await chamar(montar(http=HttpFalso(None).fabrica), "whatsapp_conversas")
    assert r.erro and "whatsapp.instancia" in r.texto
