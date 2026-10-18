"""Google Search Console: sites, desempenho, inspeção de URL e sitemaps.

Autenticação por conta de serviço (JSON no cofre): o MCP assina um JWT RS256
e troca por um token de acesso, guardado em memória até vencer. Para a conta
de serviço enxergar um site, adicione o e-mail dela como usuário no Search
Console. Enviar e apagar sitemap só com confirmar=True (um é a inversa do outro).
"""

from __future__ import annotations

import json
import time
from datetime import date, timedelta
from typing import Any, Literal
from urllib.parse import quote

import jwt
from mcp.server.mcpserver import MCPServer

from ..api import Api
from ..comum import Erro, Recursos, plano

ESCOPO = "https://www.googleapis.com/auth/webmasters"
INSPECAO = "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect"
ATRASO_DADOS_DIAS = 3  # o Search Console fecha os números com ~2-3 dias de atraso


class Google(Api):
    nome = "Google"
    base_url = "https://www.googleapis.com/webmasters/v3"

    def __init__(self, rec: Recursos):
        super().__init__(rec)
        self.segredo = self.cfg.google_segredo
        self._token: tuple[str, float] | None = None

    def _conta_servico(self) -> dict[str, Any]:
        bruto = super().token()
        try:
            sa = json.loads(bruto)
            assert sa["client_email"] and sa["private_key"]
        except (ValueError, KeyError, AssertionError):
            raise Erro(f"{self.segredo} não é o JSON de uma conta de serviço do Google") from None
        return sa

    async def token_acesso(self) -> str:
        if self._token and self._token[1] - 60 > time.time():
            return self._token[0]
        sa = self._conta_servico()
        agora = int(time.time())
        uri = sa.get("token_uri", "https://oauth2.googleapis.com/token")
        assinatura = jwt.encode({"iss": sa["client_email"], "scope": ESCOPO, "aud": uri, "iat": agora, "exp": agora + 3600},
                                sa["private_key"], algorithm="RS256")
        async with self._fabrica(timeout=30.0) as c:
            r = await c.post(uri, data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assinatura})
        if r.status_code >= 400:
            raise Erro(f"Google recusou a conta de serviço ({r.status_code}): {self.mensagem_erro(r)}")
        d = r.json()
        self._token = (d["access_token"], agora + int(d.get("expires_in", 3600)))
        return self._token[0]

    async def pedir(self, metodo: str, caminho: str, *, aceitar: tuple[int, ...] = (), **kw: Any) -> Any:
        token = await self.token_acesso()
        async with self._fabrica(base_url=self.base_url, timeout=30.0,
                                 headers={"Authorization": f"Bearer {token}", "User-Agent": "mcpires"}) as c:
            r = await c.request(metodo, caminho, **kw)
        if r.status_code in aceitar:
            return None
        if r.status_code >= 400:
            raise Erro(f"Google respondeu {r.status_code} em {metodo} {caminho.split('?')[0]}: {self.mensagem_erro(r)}")
        return r.json() if r.content else {}


def _site(site: str) -> str:
    # "sc-domain:exemplo.com.br" ou "https://exemplo.com.br/": vai inteiro, codificado, no caminho.
    if not (site.startswith("sc-domain:") or site.startswith(("http://", "https://"))):
        raise Erro("site no formato do Search Console: 'sc-domain:exemplo.com.br' ou 'https://exemplo.com.br/'")
    return quote(site, safe="")


def registrar(srv: MCPServer, rec: Recursos) -> None:
    g = Google(rec)

    @srv.tool()
    async def search_console_sites() -> dict[str, Any]:
        """Sites que a conta de serviço enxerga no Search Console e o nível de permissão."""
        d = await g.pedir("GET", "/sites")
        return {"sites": [{"site": s["siteUrl"], "permissao": s.get("permissionLevel")} for s in d.get("siteEntry", [])]}

    @srv.tool()
    async def search_console_estado(site: str, dias: int = 28, limite: int = 10) -> dict[str, Any]:
        """Desempenho no Google: cliques, impressões, CTR e posição média nos últimos `dias`,
        mais as páginas com mais cliques. Os números fecham com ~3 dias de atraso."""
        fim = date.today() - timedelta(days=ATRASO_DADOS_DIAS)
        ini = fim - timedelta(days=max(1, min(dias, 480)) - 1)
        base = {"startDate": ini.isoformat(), "endDate": fim.isoformat()}
        caminho = f"/sites/{_site(site)}/searchAnalytics/query"
        total = await g.pedir("POST", caminho, json=base)
        paginas = await g.pedir("POST", caminho, json={**base, "dimensions": ["page"], "rowLimit": min(limite, 100)})
        t = (total.get("rows") or [{}])[0]
        return {"site": site, "periodo": base,
                "cliques": t.get("clicks", 0), "impressoes": t.get("impressions", 0),
                "ctr": round(t.get("ctr", 0) * 100, 2), "posicao_media": round(t.get("position", 0), 1),
                "paginas": [{"url": r["keys"][0], "cliques": r.get("clicks", 0), "impressoes": r.get("impressions", 0)}
                            for r in paginas.get("rows", [])]}

    @srv.tool()
    async def search_console_inspecionar(site: str, url: str) -> dict[str, Any]:
        """Como o Google vê uma URL: indexada ou não, motivo, último rastreamento e robots."""
        _site(site)
        d = await g.pedir("POST", INSPECAO, json={"inspectionUrl": url, "siteUrl": site})
        r = (d.get("inspectionResult") or {}).get("indexStatusResult") or {}
        return {"url": url, "veredito": r.get("verdict"), "cobertura": r.get("coverageState"),
                "indexacao": r.get("indexingState"), "ultimo_rastreio": r.get("lastCrawlTime"),
                "robots": r.get("robotsTxtState"), "busca": r.get("pageFetchState"),
                "canonica_google": r.get("googleCanonical")}

    @srv.tool()
    async def search_console_sitemap(site: str, acao: Literal["listar", "enviar", "apagar"] = "listar",
                                     sitemap: str = "", confirmar: bool = False) -> dict[str, Any]:
        """Sitemaps do site. enviar (inversa: apagar) e apagar só com confirmar=True."""
        base = f"/sites/{_site(site)}/sitemaps"
        if acao == "listar":
            d = await g.pedir("GET", base)
            return {"site": site, "sitemaps": [{"url": s["path"], "enviado": s.get("lastSubmitted"),
                                                "erros": s.get("errors"), "avisos": s.get("warnings")}
                                               for s in d.get("sitemap", [])]}
        if not sitemap.startswith(("http://", "https://")):
            raise Erro("sitemap deve ser a URL completa (ex.: https://exemplo.com.br/sitemap.xml)")
        if not confirmar:
            return plano(f"{acao} o sitemap {sitemap} em {site}")
        await g.pedir("PUT" if acao == "enviar" else "DELETE", f"{base}/{quote(sitemap, safe='')}")
        return {"executado": True, "acao": acao, "sitemap": sitemap}
