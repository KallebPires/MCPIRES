"""WhatsApp pela Evolution API v2 (Baileys, self-hosted, pareamento por QR).

Mesmo motor que a Genesis roda na factory-01 (evoapicloud/evolution-api v2.3.6);
o compose para subir o seu está em deploy/evolution/. A chave (apikey) fica no
cofre e vai num cabeçalho próprio, não em Bearer.

Toda ação que cria tem a inversa: instância criar/apagar, conectar/desconectar,
enviar/apagar mensagem (apagar para todos, pela id que o enviar devolve).
Mandar mensagem é irreversível para quem já leu: por isso exige confirmar=True.
"""

from __future__ import annotations

import base64
import json
import re
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.utilities.types import Image
from mcp_types import TextContent

from ..api import Api
from ..comum import Erro, Recursos, plano

TIPOS_MIDIA = ("image", "video", "document", "audio")
NOME_INSTANCIA = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def jid(numero: str) -> str:
    """Destino aceito pela Evolution: número só com dígitos (com DDI) ou jid de grupo.

    Recusar formato torto aqui evita mandar mensagem para o número errado: a
    Evolution tenta "consertar" número curto e pode cair em outra pessoa."""
    n = numero.strip()
    if n.endswith(("@g.us", "@s.whatsapp.net", "@lid")):
        return n
    digitos = re.sub(r"[\s()+-]", "", n)
    if not digitos.isdigit() or not 10 <= len(digitos) <= 15:
        raise Erro(f"número inválido: {numero!r}; use DDI+DDD+número (ex.: 5521999998888) ou o jid do grupo (...@g.us)")
    return digitos


def texto_da_mensagem(m: dict[str, Any]) -> str:
    msg = m.get("message") or {}
    if msg.get("conversation"):
        return msg["conversation"]
    if (msg.get("extendedTextMessage") or {}).get("text"):
        return msg["extendedTextMessage"]["text"]
    for tipo, campo in (("imageMessage", "caption"), ("videoMessage", "caption"), ("documentMessage", "fileName")):
        if (msg.get(tipo) or {}).get(campo):
            return f"[{tipo.removesuffix('Message')}] {msg[tipo][campo]}"
    return f"[{m.get('messageType') or 'mensagem'}]"


class Evolution(Api):
    nome = "Evolution"

    def __init__(self, rec: Recursos):
        super().__init__(rec)
        self.base_url = self.cfg.whatsapp_url
        self.segredo = self.cfg.whatsapp_segredo

    def cabecalhos(self, token: str) -> dict[str, str]:
        return {"apikey": token, "User-Agent": "mcpires"}

    def mensagem_erro(self, r: Any) -> str:
        # A Evolution embrulha o erro em {"response": {"message": [...]}}.
        try:
            dados = r.json()
        except ValueError:
            return r.text[:200]
        resp = dados.get("response") if isinstance(dados, dict) else None
        if isinstance(resp, dict) and resp.get("message"):
            m = resp["message"]
            return "; ".join(map(str, m))[:300] if isinstance(m, list) else str(m)[:300]
        return super().mensagem_erro(r)

    def instancia(self, nome: str) -> str:
        nome = nome or self.cfg.whatsapp_instancia
        if not nome:
            raise Erro("informe instancia= ou configure whatsapp.instancia (veja whatsapp_instancias)")
        if not NOME_INSTANCIA.match(nome):
            raise Erro("nome de instância: só letras, números, _ e - (até 64)")
        return nome


def registrar(srv: MCPServer, rec: Recursos) -> None:
    evo = Evolution(rec)

    @srv.tool()
    async def whatsapp_instancias(acao: Literal["listar", "estado", "criar", "desconectar", "apagar"] = "listar",
                                  instancia: str = "", confirmar: bool = False) -> dict[str, Any]:
        """Instâncias (números) da Evolution. listar/estado: só leitura. criar: instância nova,
        ainda sem número (pareie com whatsapp_conectar). desconectar: logout do aparelho (inversa:
        whatsapp_conectar). apagar: remove a instância (inversa: criar + parear de novo).
        criar/desconectar/apagar exigem confirmar=True."""
        if acao == "listar":
            d = await evo.pedir("GET", "/instance/fetchInstances")
            return {"instancias": [{"nome": i.get("name"), "estado": i.get("connectionStatus"),
                                    "numero": (i.get("ownerJid") or "").split("@")[0] or None,
                                    "perfil": i.get("profileName")} for i in d or []]}
        nome = evo.instancia(instancia)
        if acao == "estado":
            d = await evo.pedir("GET", f"/instance/connectionState/{nome}")
            return {"instancia": nome, "estado": (d.get("instance") or {}).get("state")}
        if not confirmar:
            inversas = {"criar": "whatsapp_instancias acao='apagar'", "desconectar": "whatsapp_conectar",
                        "apagar": "criar de novo e parear (o histórico salvo no banco da Evolution some)"}
            return plano(f"{acao} a instância {nome} na Evolution", inversa=inversas[acao])
        if acao == "criar":
            d = await evo.pedir("POST", "/instance/create",
                                json={"instanceName": nome, "integration": "WHATSAPP-BAILEYS", "qrcode": False})
            return {"executado": True, "instancia": nome, "estado": (d.get("instance") or {}).get("status"),
                    "proximo": "whatsapp_conectar para parear", "inversa": "whatsapp_instancias acao='apagar'"}
        if acao == "desconectar":
            await evo.pedir("DELETE", f"/instance/logout/{nome}")
            return {"executado": True, "instancia": nome, "inversa": "whatsapp_conectar"}
        await evo.pedir("DELETE", f"/instance/delete/{nome}")
        return {"executado": True, "instancia": nome, "inversa": "whatsapp_instancias acao='criar' e parear de novo"}

    @srv.tool()
    async def whatsapp_conectar(instancia: str = "", numero: str = "") -> list[TextContent | Image]:
        """Pareia um número na instância: devolve o QR (imagem) para escanear em WhatsApp →
        Aparelhos conectados. Com numero= (DDI+DDD+número) devolve também o código de 8 letras
        para parear sem câmera. Não manda mensagem. Inversa: whatsapp_instancias acao='desconectar'."""
        nome = evo.instancia(instancia)
        params = {"number": jid(numero)} if numero else None
        d = await evo.pedir("GET", f"/instance/connect/{nome}", params=params)
        estado = (d.get("instance") or {}).get("state")
        if estado == "open":
            return [TextContent(type="text", text=json.dumps({"instancia": nome, "estado": "open",
                                                               "mensagem": "já está conectada"},
                                                              ensure_ascii=False))]
        resumo = {"instancia": nome, "codigo_pareamento": d.get("pairingCode"),
                  "como": "WhatsApp → Aparelhos conectados → Conectar aparelho; o QR expira em ~40 s",
                  "conferir": "whatsapp_instancias acao='estado'"}
        blocos: list[TextContent | Image] = [TextContent(type="text", text=json.dumps(resumo, ensure_ascii=False))]
        qr = str(d.get("base64") or "")
        if qr:
            blocos.append(Image(data=base64.b64decode(qr.split(",", 1)[-1]), format="png"))
        elif not d.get("pairingCode"):
            raise Erro("a Evolution não devolveu QR nem código; veja o log do container da Evolution")
        return blocos

    @srv.tool()
    async def whatsapp_enviar(numero: str, texto: str = "", midia_url: str = "",
                              tipo_midia: Literal["image", "video", "document", "audio"] = "image",
                              nome_arquivo: str = "", instancia: str = "", confirmar: bool = False) -> dict[str, Any]:
        """Manda texto ou mídia (URL pública https; texto vira legenda) para um número ou grupo.
        Exige confirmar=True. Devolve a id da mensagem: a inversa é whatsapp_apagar_mensagem
        (apaga para todos, mas quem já leu leu)."""
        nome = evo.instancia(instancia)
        destino = jid(numero)
        if not texto and not midia_url:
            raise Erro("informe texto, midia_url ou os dois")
        if midia_url and not midia_url.startswith("https://"):
            raise Erro("midia_url deve ser https pública (a Evolution baixa o arquivo de lá)")
        if not confirmar:
            return plano(f"enviar pelo WhatsApp ({nome}) para {destino}", texto=texto[:500], midia_url=midia_url,
                         aviso="quem receber pode ler antes de qualquer inversa")
        if midia_url:
            corpo = {"number": destino, "mediatype": tipo_midia, "media": midia_url, "caption": texto}
            if nome_arquivo:
                corpo["fileName"] = nome_arquivo
            d = await evo.pedir("POST", f"/message/sendMedia/{nome}", json=corpo)
        else:
            d = await evo.pedir("POST", f"/message/sendText/{nome}", json={"number": destino, "text": texto})
        chave = d.get("key") or {}
        return {"executado": True, "id": chave.get("id"), "para": chave.get("remoteJid"), "estado": d.get("status"),
                "inversa": f"whatsapp_apagar_mensagem numero='{chave.get('remoteJid')}' mensagem_id='{chave.get('id')}'"}

    @srv.tool()
    async def whatsapp_apagar_mensagem(numero: str, mensagem_id: str, instancia: str = "",
                                       confirmar: bool = False) -> dict[str, Any]:
        """Apaga para todos uma mensagem que você mandou (inversa de whatsapp_enviar). O WhatsApp
        só permite isso por ~2 dias depois do envio. Exige confirmar=True."""
        nome = evo.instancia(instancia)
        destino = jid(numero)
        if not confirmar:
            return plano(f"apagar para todos a mensagem {mensagem_id} em {destino} ({nome})")
        remote = destino if "@" in destino else f"{destino}@s.whatsapp.net"
        await evo.pedir("DELETE", f"/chat/deleteMessageForEveryone/{nome}",
                        json={"id": mensagem_id, "remoteJid": remote, "fromMe": True})
        return {"executado": True, "apagada": mensagem_id}

    @srv.tool()
    async def whatsapp_conversas(instancia: str = "", limite: int = 30) -> dict[str, Any]:
        """Conversas mais recentes da instância (contato ou grupo, nome, não lidas). Só leitura."""
        nome = evo.instancia(instancia)
        d = await evo.pedir("POST", f"/chat/findChats/{nome}", json={})
        chats = sorted(d or [], key=lambda c: str(c.get("updatedAt") or ""), reverse=True)[:max(1, min(limite, 200))]
        return {"conversas": [{"jid": c.get("remoteJid"), "nome": c.get("pushName") or c.get("name"),
                               "nao_lidas": c.get("unreadCount"), "atualizada": c.get("updatedAt"),
                               "grupo": str(c.get("remoteJid", "")).endswith("@g.us")} for c in chats]}

    @srv.tool()
    async def whatsapp_mensagens(numero: str, instancia: str = "", limite: int = 20) -> dict[str, Any]:
        """Últimas mensagens de uma conversa (número ou jid de grupo), mais nova primeiro. Só leitura."""
        nome = evo.instancia(instancia)
        destino = jid(numero)
        remote = destino if "@" in destino else f"{destino}@s.whatsapp.net"
        d = await evo.pedir("POST", f"/chat/findMessages/{nome}",
                            json={"where": {"key": {"remoteJid": remote}}, "page": 1, "offset": max(1, min(limite, 100))})
        registros = ((d.get("messages") or {}).get("records") if isinstance(d, dict) else None) or []
        return {"conversa": remote, "total": (d.get("messages") or {}).get("total") if isinstance(d, dict) else None,
                "mensagens": [{"id": (m.get("key") or {}).get("id"), "minha": (m.get("key") or {}).get("fromMe"),
                               "quem": m.get("pushName"), "quando": m.get("messageTimestamp"),
                               "texto": texto_da_mensagem(m)[:1000]} for m in registros]}

    @srv.tool()
    async def whatsapp_grupos(instancia: str = "") -> dict[str, Any]:
        """Grupos em que o número está (jid, nome, quantos participantes). Só leitura."""
        nome = evo.instancia(instancia)
        d = await evo.pedir("GET", f"/group/fetchAllGroups/{nome}", params={"getParticipants": "false"})
        return {"grupos": [{"jid": g.get("id"), "nome": g.get("subject"), "participantes": g.get("size")}
                           for g in d or []]}

    @srv.tool()
    async def whatsapp_verificar(numeros: list[str], instancia: str = "") -> dict[str, Any]:
        """Confere quais números têm WhatsApp (antes de mandar, para não errar destino). Só leitura."""
        nome = evo.instancia(instancia)
        if not numeros or len(numeros) > 50:
            raise Erro("informe de 1 a 50 números")
        d = await evo.pedir("POST", f"/chat/whatsappNumbers/{nome}", json={"numbers": [jid(n) for n in numeros]})
        return {"numeros": [{"numero": r.get("number"), "tem_whatsapp": r.get("exists"), "jid": r.get("jid")}
                            for r in d or []]}
