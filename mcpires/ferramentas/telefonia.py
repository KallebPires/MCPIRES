"""Telefonia (Twilio): buscar, comprar, configurar, listar e soltar números; regras do país.

Custo zero por padrão: buscar, listar, configurar, soltar e consultar regras não
custam nada. COMPRAR custa (mensalidade do número), então fica bloqueado mesmo
com confirmar=True até você ligar telefonia.permitir_gasto na config. Com o
gasto ligado, o preço mensal ainda precisa caber em telefonia.teto_mensal_usd.
"""

from __future__ import annotations

from typing import Any, Literal

import httpx2
from mcp.server.mcpserver import MCPServer

from ..cofre import ErroCofre
from ..comum import Erro, Recursos, plano

API = "https://api.twilio.com/2010-04-01"
PRECOS = "https://pricing.twilio.com/v2/PhoneNumbers/Countries"
REGRAS = "https://numbers.twilio.com/v2/RegulatoryCompliance/Regulations"
TIPOS = {"Local": "local", "Mobile": "mobile", "TollFree": "toll free"}


def registrar(srv: MCPServer, rec: Recursos) -> None:
    cfg = rec.cfg
    fabrica = rec.http or httpx2.AsyncClient

    def _credenciais() -> tuple[str, str]:
        try:
            return rec.cofre.obter(cfg.twilio_sid_segredo), rec.cofre.obter(cfg.twilio_token_segredo)
        except ErroCofre:
            raise Erro(f"grave {cfg.twilio_sid_segredo} e {cfg.twilio_token_segredo} no cofre") from None

    async def _pedir(metodo: str, url: str, **kw: Any) -> Any:
        sid, token = _credenciais()
        async with fabrica(timeout=30.0, auth=(sid, token)) as c:
            r = await c.request(metodo, url.replace("{sid}", sid), **kw)
        if r.status_code >= 400:
            try:
                msg = r.json().get("message", "")
            except ValueError:
                msg = r.text[:200]
            raise Erro(f"Twilio respondeu {r.status_code}: {msg}")
        return r.json() if r.content else {}

    def _numero(n: dict) -> dict:
        return {"sid": n.get("sid"), "numero": n.get("phone_number"), "nome": n.get("friendly_name"),
                "voz_url": n.get("voice_url"), "sms_url": n.get("sms_url")}

    async def _preco_mensal(pais: str, tipo: str) -> float | None:
        r = await _pedir("GET", f"{PRECOS}/{pais.upper()}")
        for p in r.get("phone_number_prices", []):
            if p.get("number_type") == TIPOS.get(tipo, tipo.lower()):
                return float(p.get("current_price") or p.get("base_price") or 0)
        return None

    @srv.tool()
    async def tel_buscar(pais: str = "BR", tipo: Literal["Local", "Mobile", "TollFree"] = "Local",
                         contem: str | None = None, ddd: str | None = None, limite: int = 20) -> dict[str, Any]:
        """Busca números disponíveis para compra (não compra nada) e mostra o preço mensal."""
        params: dict[str, Any] = {"PageSize": limite}
        if contem:
            params["Contains"] = contem
        if ddd:
            params["AreaCode"] = ddd
        r = await _pedir("GET", f"{API}/Accounts/{{sid}}/AvailablePhoneNumbers/{pais.upper()}/{tipo}.json",
                         params=params)
        return {"pais": pais.upper(), "tipo": tipo, "preco_mensal_usd": await _preco_mensal(pais, tipo),
                "numeros": [{"numero": n["phone_number"], "local": n.get("locality"), "regiao": n.get("region"),
                             "exige_endereco": n.get("address_requirements"),
                             "recursos": n.get("capabilities")} for n in r.get("available_phone_numbers", [])]}

    @srv.tool()
    async def tel_numeros() -> dict[str, Any]:
        """Números que a conta já tem."""
        r = await _pedir("GET", f"{API}/Accounts/{{sid}}/IncomingPhoneNumbers.json", params={"PageSize": 100})
        return {"numeros": [_numero(n) for n in r.get("incoming_phone_numbers", [])]}

    @srv.tool()
    async def tel_comprar(numero: str, pais: str = "BR", tipo: Literal["Local", "Mobile", "TollFree"] = "Local",
                          endereco_sid: str | None = None, pacote_sid: str | None = None,
                          confirmar: bool = False) -> dict[str, Any]:
        """Compra um número. CUSTA DINHEIRO: bloqueado até telefonia.permitir_gasto = true.

        Exige confirmar=True e preço mensal dentro de telefonia.teto_mensal_usd.
        Países como o Brasil exigem endereço/pacote regulatório (veja tel_regulatorio).
        Inversa: tel_soltar.
        """
        preco = await _preco_mensal(pais, tipo)
        if not cfg.telefonia_permitir_gasto:
            raise Erro(f"comprar número custa ~US$ {preco}/mês: bloqueado pela regra de custo zero "
                       "(ligue telefonia.permitir_gasto na config se quiser gastar)")
        if preco is None or preco > cfg.telefonia_teto_mensal_usd:
            raise Erro(f"preço mensal US$ {preco} acima do teto telefonia.teto_mensal_usd "
                       f"(US$ {cfg.telefonia_teto_mensal_usd})")
        if not confirmar:
            return plano(f"comprar {numero}", preco_mensal_usd=preco, endereco_sid=endereco_sid,
                         pacote_sid=pacote_sid)
        dados = {"PhoneNumber": numero}
        if endereco_sid:
            dados["AddressSid"] = endereco_sid
        if pacote_sid:
            dados["BundleSid"] = pacote_sid
        n = await _pedir("POST", f"{API}/Accounts/{{sid}}/IncomingPhoneNumbers.json", data=dados)
        return {"executado": True, **_numero(n), "preco_mensal_usd": preco}

    @srv.tool()
    async def tel_configurar(sid: str, voz_url: str | None = None, sms_url: str | None = None,
                             nome: str | None = None, confirmar: bool = False) -> dict[str, Any]:
        """Configura webhooks de voz/SMS (e o apelido) de um número da conta. Exige confirmar=True."""
        dados = {k: v for k, v in {"VoiceUrl": voz_url, "SmsUrl": sms_url, "FriendlyName": nome}.items() if v}
        if not dados:
            raise Erro("informe voz_url, sms_url ou nome")
        atual = _numero(await _pedir("GET", f"{API}/Accounts/{{sid}}/IncomingPhoneNumbers/{sid}.json"))
        if not confirmar:
            return plano(f"configurar {atual['numero']}", novo=dados, atual=atual)
        n = await _pedir("POST", f"{API}/Accounts/{{sid}}/IncomingPhoneNumbers/{sid}.json", data=dados)
        return {"executado": True, **_numero(n), "anterior": atual}

    @srv.tool()
    async def tel_soltar(sid: str, confirmar: bool = False) -> dict[str, Any]:
        """Solta (devolve) um número: para de cobrar e o número pode ir pra outra pessoa. Exige confirmar=True."""
        atual = _numero(await _pedir("GET", f"{API}/Accounts/{{sid}}/IncomingPhoneNumbers/{sid}.json"))
        if not confirmar:
            return plano(f"soltar o número {atual['numero']} (não dá pra garantir recomprar o mesmo)", numero=atual)
        await _pedir("DELETE", f"{API}/Accounts/{{sid}}/IncomingPhoneNumbers/{sid}.json")
        return {"executado": True, "solto": atual["numero"]}

    @srv.tool()
    async def tel_regulatorio(pais: str = "BR", tipo: Literal["local", "mobile", "toll-free"] = "local",
                              pessoa: Literal["individual", "business"] = "business") -> dict[str, Any]:
        """Requisitos regulatórios para ter número no país (documentos, endereço etc.)."""
        r = await _pedir("GET", REGRAS, params={"IsoCountry": pais.upper(), "NumberType": tipo,
                                               "EndUserType": pessoa, "IncludeConstraints": "true"})
        regras = []
        for reg in r.get("results", []):
            req = reg.get("requirements") or {}
            # a Twilio manda documentos como lista de grupos ("um destes")
            docs = [d for g in req.get("supporting_document", []) for d in (g if isinstance(g, list) else [g])]
            regras.append({
                "nome": reg.get("friendly_name"), "sid": reg.get("sid"),
                "dados_pessoais": [c.get("name") for c in req.get("end_user", [])],
                "documentos": [d.get("name") for d in docs],
            })
        return {"pais": pais.upper(), "tipo": tipo, "pessoa": pessoa, "regras": regras}
