"""Meta (Instagram profissional) pela Graph API: listar, publicar e medir posts.

Publicar é a única ação do MCP sem inversa pela API: o Instagram não deixa
apagar um post publicado por API (só no app). Por isso o plano, sem
confirmar=True, avisa isso antes, e a publicação exige confirmar=True.
"""

from __future__ import annotations

import asyncio
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer

from ..api import Api
from ..comum import Erro, Recursos, plano

CAMPOS_POST = "id,caption,media_type,permalink,timestamp,like_count,comments_count"
METRICAS_PADRAO = ["reach", "likes", "comments", "saved", "shares"]


class Meta(Api):
    nome = "Meta"

    def __init__(self, rec: Recursos):
        super().__init__(rec)
        self.base_url = f"{self.cfg.meta_api}/{self.cfg.meta_versao}"
        self.segredo = self.cfg.meta_segredo

    def ig(self) -> str:
        if not self.cfg.meta_ig_usuario:
            raise Erro("configure meta.ig_usuario (id da conta Instagram profissional)")
        return self.cfg.meta_ig_usuario


def registrar(srv: MCPServer, rec: Recursos) -> None:
    meta = Meta(rec)

    @srv.tool()
    async def meta_posts(acao: Literal["listar", "publicar"] = "listar", imagem_url: str = "", legenda: str = "",
                         limite: int = 12, confirmar: bool = False) -> dict[str, Any]:
        """Posts do Instagram. listar: últimos posts com curtidas e comentários. publicar: post de
        imagem (URL pública https) com legenda. ATENÇÃO: post publicado não pode ser apagado pela
        API, só no app; por isso publicar exige confirmar=True."""
        ig = meta.ig()
        if acao == "listar":
            d = await meta.pedir("GET", f"/{ig}/media", params={"fields": CAMPOS_POST, "limit": min(limite, 50)})
            return {"posts": [{"id": p["id"], "tipo": p.get("media_type"), "link": p.get("permalink"),
                               "data": p.get("timestamp"), "curtidas": p.get("like_count"),
                               "comentarios": p.get("comments_count"), "legenda": (p.get("caption") or "")[:200]}
                              for p in d.get("data", [])]}
        if not imagem_url.startswith("https://"):
            raise Erro("imagem_url deve ser uma URL pública https (o Instagram baixa a imagem de lá)")
        if len(legenda) > 2200:
            raise Erro(f"legenda com {len(legenda)} caracteres; o Instagram aceita até 2.200")
        if not confirmar:
            return plano(f"publicar no Instagram {ig} a imagem {imagem_url}", legenda=legenda,
                         aviso="sem inversa pela API: para apagar depois, só pelo app do Instagram")
        cont = await meta.pedir("POST", f"/{ig}/media", data={"image_url": imagem_url, "caption": legenda})
        # O contêiner processa a imagem antes de poder publicar: espera FINISHED.
        for _ in range(10):
            st = await meta.pedir("GET", f"/{cont['id']}", params={"fields": "status_code"})
            if st.get("status_code") == "FINISHED":
                break
            if st.get("status_code") == "ERROR":
                raise Erro("o Instagram recusou a imagem (formato ou tamanho); nada foi publicado")
            await asyncio.sleep(2)
        else:
            raise Erro("o Instagram não terminou de processar a imagem em 20 s; nada foi publicado")
        pub = await meta.pedir("POST", f"/{ig}/media_publish", data={"creation_id": cont["id"]})
        d = await meta.pedir("GET", f"/{pub['id']}", params={"fields": "permalink"})
        return {"executado": True, "id": pub["id"], "link": d.get("permalink"),
                "inversa": "não existe pela API: apague pelo app do Instagram se precisar"}

    @srv.tool()
    async def meta_insights(media_id: str, metricas: list[str] | None = None) -> dict[str, Any]:
        """Métricas de um post do Instagram (alcance, curtidas, comentários, salvos,
        compartilhamentos). Só leitura."""
        if not media_id.isdigit():
            raise Erro("media_id é o id numérico do post (veja meta_posts acao='listar')")
        d = await meta.pedir("GET", f"/{media_id}/insights", params={"metric": ",".join(metricas or METRICAS_PADRAO)})
        return {"id": media_id, "metricas": {m["name"]: (m.get("values") or [{}])[0].get("value") for m in d.get("data", [])}}
