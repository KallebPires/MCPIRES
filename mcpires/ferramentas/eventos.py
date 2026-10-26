"""Eventos e ingressos (Ticketmaster Discovery API, grátis, só leitura).

A Discovery API exige a chave na URL (?apikey=); ela nunca vai para resposta
nem erro, e o filtro de log do servidor mascara valores do cofre.
"""

from __future__ import annotations

from typing import Any

import httpx2
from mcp.server.mcpserver import MCPServer

from ..cofre import ErroCofre
from ..comum import Erro, Recursos

API = "https://app.ticketmaster.com/discovery/v2"


def _evento(e: dict) -> dict:
    datas = e.get("dates", {})
    inicio = datas.get("start", {})
    vendas = (e.get("sales") or {}).get("public", {})
    locais = (e.get("_embedded") or {}).get("venues", [])
    return {
        "id": e["id"], "nome": e.get("name"), "link_ingressos": e.get("url"),
        "data": inicio.get("dateTime") or inicio.get("localDate"), "hora_local": inicio.get("localTime"),
        "situacao": (datas.get("status") or {}).get("code"),
        "local": [{"nome": v.get("name"), "cidade": (v.get("city") or {}).get("name"),
                   "pais": (v.get("country") or {}).get("countryCode")} for v in locais],
        "precos": [{"tipo": p.get("type"), "moeda": p.get("currency"), "min": p.get("min"), "max": p.get("max")}
                   for p in e.get("priceRanges", [])],
        "vendas": {"inicio": vendas.get("startDateTime"), "fim": vendas.get("endDateTime")},
        "classificacao": [c.get("segment", {}).get("name") for c in e.get("classifications", [])],
    }


def registrar(srv: MCPServer, rec: Recursos) -> None:
    cfg = rec.cfg
    fabrica = rec.http or httpx2.AsyncClient

    async def _pedir(caminho: str, params: dict[str, Any]) -> Any:
        try:
            chave = rec.cofre.obter(cfg.ticketmaster_segredo)
        except ErroCofre:
            raise Erro(f"segredo {cfg.ticketmaster_segredo} ausente; grave com: mcpires segredo gravar "
                       f"{cfg.ticketmaster_segredo}") from None
        async with fabrica(base_url=API, timeout=30.0) as c:
            r = await c.get(caminho, params={**params, "apikey": chave})
        if r.status_code >= 400:
            try:
                msg = r.json().get("fault", {}).get("faultstring") or r.json().get("errors", [{}])[0].get("detail", "")
            except (ValueError, IndexError, AttributeError):
                msg = ""
            raise Erro(f"Ticketmaster respondeu {r.status_code}: {rec.cofre.mascarar(str(msg))}")
        return r.json()

    @srv.tool()
    async def eventos_buscar(termo: str | None = None, pais: str | None = None, cidade: str | None = None,
                             desde: str | None = None, ate: str | None = None, limite: int = 20) -> dict[str, Any]:
        """Busca eventos (shows, esportes, teatro) com preços e link de ingressos.

        pais: código ISO (BR, US, PT...). desde/ate: AAAA-MM-DD.
        """
        params: dict[str, Any] = {"size": min(limite, 200), "sort": "date,asc"}
        for chave, valor in {"keyword": termo, "countryCode": pais and pais.upper(), "city": cidade}.items():
            if valor:
                params[chave] = valor
        if desde:
            params["startDateTime"] = f"{desde}T00:00:00Z"
        if ate:
            params["endDateTime"] = f"{ate}T23:59:59Z"
        r = await _pedir("/events.json", params)
        eventos = (r.get("_embedded") or {}).get("events", [])
        return {"total": (r.get("page") or {}).get("totalElements", len(eventos)),
                "eventos": [_evento(e) for e in eventos]}

    @srv.tool()
    async def evento_detalhes(id: str) -> dict[str, Any]:
        """Detalhes de um evento: datas, local, faixas de preço, vendas, avisos e link de compra."""
        e = await _pedir(f"/events/{id}.json", {})
        return {**_evento(e), "aviso": e.get("pleaseNote"), "info": e.get("info"),
                "limite_ingressos": (e.get("ticketLimit") or {}).get("info")}
