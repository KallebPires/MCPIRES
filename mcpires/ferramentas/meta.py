"""Meta Graph API (Facebook e Instagram): posts, Reels, insights e catálogo.

Grátis: a Graph API não cobra (o que custa é anúncio, e aqui não tem anúncio).
Publicar, apagar e mexer no catálogo só agem com confirmar=True.
O token vai no cabeçalho Authorization, nunca na URL.
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

import httpx2
from mcp.server.mcpserver import MCPServer

from ..cofre import ErroCofre
from ..comum import Erro, Recursos, plano

ESPERA_REEL_S = 300
INTERVALO_REEL_S = 5.0
CAMPOS_CATALOGO = {"name", "description", "price", "sale_price", "availability", "inventory", "url",
                   "image_url", "brand", "condition"}


def registrar(srv: MCPServer, rec: Recursos) -> None:
    cfg = rec.cfg
    fabrica = rec.http or httpx2.AsyncClient
    dormir = rec.extras.get("dormir", asyncio.sleep)

    def _base() -> str:
        return f"https://graph.facebook.com/{cfg.meta_versao}"

    def _id(qual: str) -> str:
        valor = {"pagina": cfg.meta_pagina, "instagram": cfg.meta_instagram, "catalogo": cfg.meta_catalogo}[qual]
        if not valor:
            raise Erro(f"configure meta.{qual} (o id) no config.toml")
        return valor

    async def _pedir(metodo: str, caminho: str, **kw: Any) -> Any:
        try:
            token = rec.cofre.obter(cfg.meta_segredo)
        except ErroCofre:
            raise Erro(f"segredo {cfg.meta_segredo} ausente; grave com: mcpires segredo gravar {cfg.meta_segredo}") from None
        async with fabrica(base_url=_base(), timeout=60.0, headers={"Authorization": f"Bearer {token}"}) as c:
            r = await c.request(metodo, caminho, **kw)
        try:
            corpo = r.json()
        except ValueError:
            corpo = {}
        if r.status_code >= 400 or "error" in corpo:
            erro = corpo.get("error", {})
            raise Erro(f"Meta respondeu {r.status_code}: {erro.get('message', r.text[:200])}")
        return corpo

    @srv.tool()
    async def meta_posts(rede: Literal["facebook", "instagram"] = "instagram", limite: int = 10) -> dict[str, Any]:
        """Últimos posts da página do Facebook ou da conta do Instagram."""
        if rede == "facebook":
            r = await _pedir("GET", f"/{_id('pagina')}/posts",
                             params={"fields": "id,message,created_time,permalink_url", "limit": limite})
            return {"rede": rede, "posts": [{"id": p["id"], "texto": p.get("message", ""), "data": p.get("created_time"),
                                             "link": p.get("permalink_url")} for p in r.get("data", [])]}
        r = await _pedir("GET", f"/{_id('instagram')}/media", params={
            "fields": "id,caption,media_type,timestamp,permalink,like_count,comments_count", "limit": limite})
        return {"rede": rede, "posts": [{"id": p["id"], "texto": p.get("caption", ""), "tipo": p.get("media_type"),
                                         "data": p.get("timestamp"), "link": p.get("permalink"),
                                         "curtidas": p.get("like_count"), "comentarios": p.get("comments_count")}
                                        for p in r.get("data", [])]}

    @srv.tool()
    async def meta_publicar(rede: Literal["facebook", "instagram"], texto: str, imagem_url: str | None = None,
                            link: str | None = None, confirmar: bool = False) -> dict[str, Any]:
        """Publica um post. Facebook: texto (+ link ou imagem). Instagram: imagem_url obrigatória.

        Exige confirmar=True. Inversa: meta_apagar.
        """
        if rede == "instagram" and not imagem_url:
            raise Erro("no Instagram o post precisa de imagem_url (URL pública da imagem)")
        if not confirmar:
            return plano(f"publicar no {rede}", texto=texto[:300], imagem_url=imagem_url, link=link)
        if rede == "facebook":
            if imagem_url:
                r = await _pedir("POST", f"/{_id('pagina')}/photos", data={"url": imagem_url, "caption": texto})
            else:
                dados = {"message": texto} | ({"link": link} if link else {})
                r = await _pedir("POST", f"/{_id('pagina')}/feed", data=dados)
            return {"executado": True, "rede": rede, "id": r.get("post_id") or r.get("id")}
        ig = _id("instagram")
        container = await _pedir("POST", f"/{ig}/media", data={"image_url": imagem_url, "caption": texto})
        r = await _pedir("POST", f"/{ig}/media_publish", data={"creation_id": container["id"]})
        return {"executado": True, "rede": rede, "id": r["id"]}

    @srv.tool()
    async def meta_reel(video_url: str | None = None, legenda: str = "", capa_url: str | None = None,
                        container: str | None = None, confirmar: bool = False) -> dict[str, Any]:
        """Publica um Reel no Instagram a partir de um vídeo em URL pública. Exige confirmar=True.

        Espera o Instagram processar o vídeo (até 5 min) antes de publicar. Se
        passar disso, devolve o `container`: chame de novo com container=... para
        continuar sem reenviar o vídeo.
        """
        if not video_url and not container:
            raise Erro("informe video_url (ou container para continuar um envio)")
        if not confirmar:
            return plano("publicar Reel no Instagram", video_url=video_url, container=container,
                         legenda=legenda[:300])
        ig = _id("instagram")
        if not container:
            dados = {"media_type": "REELS", "video_url": video_url, "caption": legenda}
            if capa_url:
                dados["cover_url"] = capa_url
            container = (await _pedir("POST", f"/{ig}/media", data=dados))["id"]
        limite = time.monotonic() + ESPERA_REEL_S
        estado = "IN_PROGRESS"
        while time.monotonic() < limite:
            estado = (await _pedir("GET", f"/{container}", params={"fields": "status_code"})).get("status_code")
            if estado == "FINISHED":
                break
            if estado in ("ERROR", "EXPIRED"):
                raise Erro(f"o Instagram não processou o vídeo (status {estado})")
            await dormir(INTERVALO_REEL_S)
        if estado != "FINISHED":
            return {"executado": False, "container": container, "status": estado,
                    "motivo": "vídeo ainda processando; chame meta_reel(container=..., confirmar=True) depois"}
        r = await _pedir("POST", f"/{ig}/media_publish", data={"creation_id": container})
        return {"executado": True, "id": r["id"]}

    @srv.tool()
    async def meta_apagar(post_id: str, confirmar: bool = False) -> dict[str, Any]:
        """Apaga um post (inversa de meta_publicar). Exige confirmar=True.

        Funciona para posts do Facebook; para o Instagram depende de a API permitir
        apagar aquela mídia (se não permitir, o erro da Meta volta aqui).
        """
        if not confirmar:
            return plano(f"apagar o post {post_id}")
        await _pedir("DELETE", f"/{post_id}")
        return {"executado": True, "apagado": post_id}

    @srv.tool()
    async def meta_insights(rede: Literal["facebook", "instagram"] = "instagram", dias: int = 7,
                            metricas: list[str] | None = None) -> dict[str, Any]:
        """Métricas diárias da conta (alcance, visitas ao perfil...). `metricas` troca o padrão."""
        ate = datetime.now(timezone.utc)
        desde = ate - timedelta(days=dias)
        if rede == "facebook":
            alvo, padrao = _id("pagina"), ["page_impressions_unique", "page_post_engagements"]
        else:
            alvo, padrao = _id("instagram"), ["reach", "profile_views"]
        r = await _pedir("GET", f"/{alvo}/insights", params={
            "metric": ",".join(metricas or padrao), "period": "day",
            "since": int(desde.timestamp()), "until": int(ate.timestamp())})
        return {"rede": rede, "metricas": {
            m["name"]: [{"data": v.get("end_time"), "valor": v.get("value")} for v in m.get("values", [])]
            for m in r.get("data", [])}}

    @srv.tool()
    async def meta_catalogo(limite: int = 50, busca: str | None = None) -> dict[str, Any]:
        """Produtos do catálogo (Commerce Manager)."""
        params: dict[str, Any] = {"fields": "id,retailer_id,name,price,sale_price,availability,inventory,url",
                                  "limit": limite}
        if busca:
            params["filter"] = f'{{"name":{{"i_contains":"{busca}"}}}}'
        r = await _pedir("GET", f"/{_id('catalogo')}/products", params=params)
        return {"produtos": r.get("data", [])}

    @srv.tool()
    async def meta_catalogo_atualizar(itens: list[dict[str, Any]], confirmar: bool = False) -> dict[str, Any]:
        """Atualiza produtos do catálogo em lote. itens: [{"retailer_id": "SKU1", "campos": {"price": "99.90 BRL"}}].

        Campos aceitos: name, description, price, sale_price, availability, inventory,
        url, image_url, brand, condition. Devolve os valores anteriores (para desfazer,
        chame de novo com eles). Exige confirmar=True.
        """
        requisicoes, ids = [], []
        for item in itens:
            rid, campos = item.get("retailer_id"), item.get("campos") or {}
            invalidos = set(campos) - CAMPOS_CATALOGO
            if not rid or not campos or invalidos:
                raise Erro(f"item inválido ({rid}): campos não aceitos {sorted(invalidos)}" if invalidos
                           else "cada item precisa de retailer_id e campos")
            ids.append(rid)
            requisicoes.append({"method": "UPDATE", "data": {"id": rid, **campos}})
        atuais = await _pedir("GET", f"/{_id('catalogo')}/products", params={
            "fields": "retailer_id," + ",".join(sorted(CAMPOS_CATALOGO - {"image_url"})),
            "filter": '{"retailer_id":{"is_any":[' + ",".join(f'"{i}"' for i in ids) + "]}}", "limit": len(ids)})
        anteriores = {p.get("retailer_id"): p for p in atuais.get("data", [])}
        antes = [{"retailer_id": i["retailer_id"],
                  "campos": {k: anteriores.get(i["retailer_id"], {}).get(k) for k in i["campos"]}} for i in itens]
        if not confirmar:
            return plano(f"atualizar {len(itens)} produto(s) do catálogo", depois=itens, antes=antes)
        r = await _pedir("POST", f"/{_id('catalogo')}/items_batch",
                         json={"item_type": "PRODUCT_ITEM", "requests": requisicoes})
        return {"executado": True, "handles": r.get("handles", []), "antes": antes,
                "como_desfazer": "meta_catalogo_atualizar(itens=antes, confirmar=True)"}
