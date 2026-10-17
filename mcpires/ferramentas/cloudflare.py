"""Cloudflare: inventário, DNS, cache e REST genérico (token do cofre).

Tudo que muda algo só age com confirmar=True. DNS tem a inversa (criar/apagar);
limpar cache não precisa de inversa (a borda busca de novo na origem).
A publicação de sites de cliente não mora aqui: é a fábrica (fabrica publicar).
"""

from __future__ import annotations

from typing import Any, Literal

from mcp.server.mcpserver import MCPServer

from ..api import Api
from ..comum import Erro, Recursos, plano


class Cloudflare(Api):
    nome = "Cloudflare"

    def __init__(self, rec: Recursos):
        super().__init__(rec)
        self.base_url = self.cfg.cloudflare_api
        self.segredo = self.cfg.cloudflare_segredo

    async def resultado(self, metodo: str, caminho: str, **kw: Any) -> Any:
        """Desembrulha o envelope {success, errors, result} da API v4."""
        dados = await self.pedir(metodo, caminho, **kw)
        if isinstance(dados, dict) and dados.get("success") is False:
            raise Erro("Cloudflare: " + "; ".join(e.get("message", "") for e in dados.get("errors", [])))
        return dados.get("result") if isinstance(dados, dict) else dados

    def conta(self) -> str:
        if self.cfg.cloudflare_conta:
            return self.cfg.cloudflare_conta
        if self.rec.cofre.existe("CLOUDFLARE_ACCOUNT_ID"):
            return self.rec.cofre.obter("CLOUDFLARE_ACCOUNT_ID")
        raise Erro("configure cloudflare.conta (account id) ou grave CLOUDFLARE_ACCOUNT_ID no cofre")

    async def zona(self, dominio: str) -> dict[str, Any]:
        """Zona de um domínio ou subdomínio. Testa do sufixo mais longo para o mais
        curto: pegar só os dois últimos rótulos quebraria em .com.br (viraria "com.br")."""
        rotulos = dominio.strip(".").lower().split(".")
        for i in range(len(rotulos) - 1):
            candidato = ".".join(rotulos[i:])
            zonas = await self.resultado("GET", "/zones", params={"name": candidato})
            if zonas:
                return zonas[0]
        raise Erro(f"nenhuma zona da conta cobre {dominio}")


def registrar(srv: MCPServer, rec: Recursos) -> None:
    cf = Cloudflare(rec)

    @srv.tool()
    async def cloudflare_inventario() -> dict[str, Any]:
        """Zonas (domínios) e Workers da conta da Cloudflare. Só leitura."""
        zonas = await cf.resultado("GET", "/zones", params={"per_page": 50})
        workers = await cf.resultado("GET", f"/accounts/{cf.conta()}/workers/scripts")
        return {"zonas": [{"nome": z["name"], "id": z["id"], "estado": z.get("status")} for z in zonas or []],
                "workers": sorted([{"nome": w["id"], "modificado": w.get("modified_on")} for w in workers or []],
                                  key=lambda w: w["nome"])}

    @srv.tool()
    async def cloudflare_dns(acao: Literal["listar", "criar", "apagar"], dominio: str, nome: str = "",
                             tipo: Literal["A", "AAAA", "CNAME", "TXT", "MX"] = "CNAME", conteudo: str = "",
                             proxied: bool = True, id: str = "", confirmar: bool = False) -> dict[str, Any]:
        """DNS de uma zona. listar: registros (filtra por nome se dado). criar: novo registro
        (inversa: apagar). apagar: pelo id. Criar e apagar só com confirmar=True."""
        z = await cf.zona(dominio)
        base = f"/zones/{z['id']}/dns_records"
        if acao == "listar":
            regs = await cf.resultado("GET", base, params={"per_page": 100, **({"name": nome} if nome else {})})
            return {"zona": z["name"], "registros": [{"id": r["id"], "tipo": r["type"], "nome": r["name"],
                                                      "conteudo": r["content"], "proxied": r.get("proxied")} for r in regs]}
        if acao == "criar":
            if not nome or not conteudo:
                raise Erro("criar exige nome e conteudo")
            corpo = {"type": tipo, "name": nome, "content": conteudo, "proxied": proxied, "ttl": 1}
            if not confirmar:
                return plano(f"criar {tipo} {nome} -> {conteudo} na zona {z['name']}", **corpo)
            r = await cf.resultado("POST", base, json=corpo)
            return {"executado": True, "id": r["id"], "inversa": f"cloudflare_dns(acao='apagar', dominio='{dominio}', id='{r['id']}')"}
        if not id:
            raise Erro("apagar exige o id do registro (veja acao='listar')")
        if not confirmar:
            return plano(f"apagar o registro {id} da zona {z['name']}")
        await cf.resultado("DELETE", f"{base}/{id}")
        return {"executado": True, "apagado": id}

    @srv.tool()
    async def cloudflare_cache(dominio: str, urls: list[str] | None = None, tudo: bool = False,
                               confirmar: bool = False) -> dict[str, Any]:
        """Limpa o cache da borda: URLs específicas ou tudo da zona. Só com confirmar=True."""
        if not urls and not tudo:
            raise Erro("informe urls ou tudo=True")
        z = await cf.zona(dominio)
        corpo: dict[str, Any] = {"purge_everything": True} if tudo else {"files": urls}
        if not confirmar:
            return plano(f"limpar cache da zona {z['name']}", **corpo)
        await cf.resultado("POST", f"/zones/{z['id']}/purge_cache", json=corpo)
        return {"executado": True, "zona": z["name"], **corpo}

    @srv.tool()
    async def cloudflare_rest(metodo: Literal["GET", "POST", "PUT", "PATCH", "DELETE"], caminho: str,
                              corpo: dict[str, Any] | None = None, confirmar: bool = False) -> dict[str, Any]:
        """Chamada direta à API v4 da Cloudflare (caminho começando com /). GET roda direto;
        qualquer outro método só com confirmar=True."""
        if not caminho.startswith("/") or "://" in caminho:
            raise Erro("caminho relativo à API, começando com / (ex.: /zones)")
        if metodo != "GET" and not confirmar:
            return plano(f"{metodo} {caminho}", corpo=corpo)
        return {"resultado": await cf.resultado(metodo, caminho, **({"json": corpo} if corpo is not None else {}))}
