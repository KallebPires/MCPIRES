"""Cliente REST do GitHub compartilhado pelas ferramentas (github, factory).

Existe para que só um lugar saiba ler o token do cofre e traduzir erro HTTP em
mensagem: duas cópias dessa regra divergiriam.
"""

from __future__ import annotations

from typing import Any

import httpx2

from .cofre import ErroCofre
from .comum import Erro, Recursos

TEMPO = 30.0


class GitHub:
    def __init__(self, rec: Recursos):
        self.rec = rec
        self.cfg = rec.cfg
        self._fabrica = rec.http or httpx2.AsyncClient

    def repo(self, repo: str | None) -> str:
        r = repo or self.cfg.github_repo_padrao
        if not r or r.count("/") != 1:
            raise Erro("informe repo='dono/nome' (ou configure github.repo_padrao)")
        return r

    def cliente(self) -> Any:
        try:
            token = self.rec.cofre.obter(self.cfg.github_segredo)
        except ErroCofre:
            raise Erro(f"segredo {self.cfg.github_segredo} ausente; grave com: mcpires segredo gravar "
                       f"{self.cfg.github_segredo}") from None
        return self._fabrica(
            base_url=self.cfg.github_api,
            timeout=TEMPO,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                     "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "mcpires"},
        )

    async def pedir(self, metodo: str, caminho: str, *, aceitar: tuple[int, ...] = (), **kw: Any) -> Any:
        async with self.cliente() as c:
            r = await c.request(metodo, caminho, **kw)
        if r.status_code >= 400 and r.status_code not in aceitar:
            try:
                msg = r.json().get("message", "")
            except ValueError:
                msg = r.text[:200]
            raise Erro(f"GitHub respondeu {r.status_code} em {metodo} {caminho}: {msg}")
        if r.status_code in aceitar:
            return None
        return r.json() if r.content else {}

    def url_graphql(self) -> str:
        api = self.cfg.github_api
        return api[: -len("/v3")] + "/graphql" if api.endswith("/api/v3") else api + "/graphql"
