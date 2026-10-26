"""Google Search Console: estado do site, inspecionar URL, sitemaps e verificar domínio novo.

Grátis: as APIs do Search Console e de Site Verification não cobram. A conta
de serviço precisa estar como usuário (ou dona) da propriedade no Search Console.
A verificação de domínio cria o TXT pela Cloudflare (mesmo token das outras
ferramentas Cloudflare) e só age com confirmar=True.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any
from urllib.parse import quote

import httpx2
from mcp.server.mcpserver import MCPServer

from ..cofre import ErroCofre
from ..comum import Erro, Recursos, plano
from ..google import ContaServico

WEBMASTERS = "https://www.googleapis.com/webmasters/v3"
INSPECAO = "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect"
VERIFICACAO = "https://www.googleapis.com/siteVerification/v1"
ESCOPOS = ["https://www.googleapis.com/auth/webmasters",
           "https://www.googleapis.com/auth/siteverification"]


def _site(site: str) -> str:
    return quote(site, safe="")


def registrar(srv: MCPServer, rec: Recursos) -> None:
    cfg = rec.cfg
    fabrica = rec.http or httpx2.AsyncClient
    conta = ContaServico(rec.cofre, cfg.google_segredo, fabrica, ESCOPOS)

    async def _pedir(metodo: str, url: str, **kw: Any) -> Any:
        token = await conta.token()
        async with fabrica(timeout=60.0, headers={"Authorization": f"Bearer {token}"}) as c:
            r = await c.request(metodo, url, **kw)
        if r.status_code >= 400:
            try:
                msg = r.json().get("error", {}).get("message", "")
            except ValueError:
                msg = r.text[:200]
            raise Erro(f"Google respondeu {r.status_code}: {msg}")
        return r.json() if r.content else {}

    async def _cloudflare(metodo: str, caminho: str, **kw: Any) -> Any:
        try:
            token = rec.cofre.obter(cfg.cloudflare_segredo)
        except ErroCofre:
            raise Erro(f"para criar o TXT preciso do segredo {cfg.cloudflare_segredo}") from None
        async with fabrica(base_url=cfg.cloudflare_api, timeout=30.0,
                           headers={"Authorization": f"Bearer {token}"}) as c:
            r = await c.request(metodo, caminho, **kw)
        corpo = r.json()
        if r.status_code >= 400 or not corpo.get("success", False):
            raise Erro(f"Cloudflare respondeu {r.status_code}: {corpo.get('errors')}")
        return corpo["result"]

    @srv.tool()
    async def sc_sites() -> dict[str, Any]:
        """Propriedades do Search Console que a conta de serviço enxerga."""
        r = await _pedir("GET", f"{WEBMASTERS}/sites")
        return {"conta_de_servico": conta.email(),
                "sites": [{"site": s["siteUrl"], "permissao": s.get("permissionLevel")}
                          for s in r.get("siteEntry", [])]}

    @srv.tool()
    async def sc_estado(site: str, dias: int = 28) -> dict[str, Any]:
        """Estado de um site: cliques, impressões, CTR, posição, páginas top e sitemaps.

        site: 'sc-domain:exemplo.com' ou 'https://exemplo.com/'.
        """
        fim = date.today() - timedelta(days=2)  # o Search Console tem ~2 dias de atraso
        inicio = fim - timedelta(days=dias)
        base = {"startDate": inicio.isoformat(), "endDate": fim.isoformat()}
        totais = await _pedir("POST", f"{WEBMASTERS}/sites/{_site(site)}/searchAnalytics/query", json=base)
        paginas = await _pedir("POST", f"{WEBMASTERS}/sites/{_site(site)}/searchAnalytics/query",
                               json={**base, "dimensions": ["page"], "rowLimit": 10})
        sitemaps = await _pedir("GET", f"{WEBMASTERS}/sites/{_site(site)}/sitemaps")
        linha = (totais.get("rows") or [{}])[0]
        return {
            "site": site, "periodo": base,
            "cliques": linha.get("clicks", 0), "impressoes": linha.get("impressions", 0),
            "ctr": round(linha.get("ctr", 0) * 100, 2), "posicao_media": round(linha.get("position", 0), 1),
            "paginas_top": [{"pagina": p["keys"][0], "cliques": p["clicks"], "impressoes": p["impressions"]}
                            for p in paginas.get("rows", [])],
            "sitemaps": [{"caminho": s["path"], "ultimo_envio": s.get("lastSubmitted"),
                          "pendente": s.get("isPending"), "erros": s.get("errors"), "avisos": s.get("warnings")}
                         for s in sitemaps.get("sitemap", [])],
        }

    @srv.tool()
    async def sc_inspecionar(url: str, site: str) -> dict[str, Any]:
        """Inspeciona uma URL: indexada ou não, por quê, último rastreio, canônica e mobile."""
        r = await _pedir("POST", INSPECAO, json={"inspectionUrl": url, "siteUrl": site})
        ir = r.get("inspectionResult", {})
        idx = ir.get("indexStatusResult", {})
        return {
            "url": url, "veredito": idx.get("verdict"), "cobertura": idx.get("coverageState"),
            "indexacao": idx.get("indexingState"), "robots": idx.get("robotsTxtState"),
            "ultimo_rastreio": idx.get("lastCrawlTime"), "canonica_google": idx.get("googleCanonical"),
            "canonica_declarada": idx.get("userCanonical"),
            "mobile": (ir.get("mobileUsabilityResult") or {}).get("verdict"),
            "link": ir.get("inspectionResultLink"),
        }

    @srv.tool()
    async def sc_sitemap_enviar(site: str, sitemap: str, confirmar: bool = False) -> dict[str, Any]:
        """Envia um sitemap (URL completa) ao Search Console. Exige confirmar=True. Inversa: sc_sitemap_remover."""
        if not confirmar:
            return plano(f"enviar sitemap {sitemap} para {site}")
        await _pedir("PUT", f"{WEBMASTERS}/sites/{_site(site)}/sitemaps/{_site(sitemap)}")
        return {"executado": True, "site": site, "sitemap": sitemap}

    @srv.tool()
    async def sc_sitemap_remover(site: str, sitemap: str, confirmar: bool = False) -> dict[str, Any]:
        """Remove um sitemap do Search Console. Exige confirmar=True."""
        if not confirmar:
            return plano(f"remover sitemap {sitemap} de {site}")
        await _pedir("DELETE", f"{WEBMASTERS}/sites/{_site(site)}/sitemaps/{_site(sitemap)}")
        return {"executado": True, "site": site, "sitemap": sitemap}

    @srv.tool()
    async def sc_verificar_dominio(dominio: str, confirmar: bool = False) -> dict[str, Any]:
        """Verifica um domínio novo no Google e cria a propriedade sc-domain:<dominio>.

        Pede o token ao Google, cria o TXT na Cloudflare (se ainda não existir),
        verifica e adiciona a propriedade. Exige confirmar=True. Se o DNS ainda
        não propagou, rode de novo em alguns minutos (é idempotente).
        Inversa: sc_remover_site.
        """
        recurso = {"site": {"type": "INET_DOMAIN", "identifier": dominio}, "verificationMethod": "DNS_TXT"}
        token_txt = (await _pedir("POST", f"{VERIFICACAO}/token", json=recurso))["token"]
        if not confirmar:
            return plano(f"verificar {dominio} no Google e criar a propriedade sc-domain:{dominio}",
                         dns={"tipo": "TXT", "nome": dominio, "conteudo": token_txt})
        zonas = await _cloudflare("GET", "/zones", params={"name": dominio})
        if not zonas:
            raise Erro(f"{dominio} não é uma zona da sua Cloudflare; crie o TXT à mão: {token_txt}")
        zid = zonas[0]["id"]
        existentes = await _cloudflare("GET", f"/zones/{zid}/dns_records", params={"type": "TXT", "name": dominio})
        txt_criado = False
        if not any(r.get("content", "").strip('"') == token_txt for r in existentes):
            await _cloudflare("POST", f"/zones/{zid}/dns_records",
                              json={"type": "TXT", "name": dominio, "content": token_txt, "ttl": 120})
            txt_criado = True
        try:
            await _pedir("POST", f"{VERIFICACAO}/webResource", params={"verificationMethod": "DNS_TXT"},
                         json={"site": recurso["site"]})
        except Erro as e:
            return {"executado": False, "txt_criado": txt_criado,
                    "motivo": f"Google ainda não viu o TXT ({e}); rode de novo em alguns minutos"}
        await _pedir("PUT", f"{WEBMASTERS}/sites/{_site('sc-domain:' + dominio)}")
        return {"executado": True, "verificado": True, "propriedade": f"sc-domain:{dominio}",
                "txt_criado": txt_criado, "dono": conta.email()}

    @srv.tool()
    async def sc_remover_site(site: str, confirmar: bool = False) -> dict[str, Any]:
        """Remove uma propriedade da lista do Search Console da conta. Exige confirmar=True."""
        if not confirmar:
            return plano(f"remover a propriedade {site} do Search Console")
        await _pedir("DELETE", f"{WEBMASTERS}/sites/{_site(site)}")
        return {"executado": True, "site": site}
