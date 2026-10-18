"""Cliente REST do GitHub (token fine-grained no cofre), usado por github e factory."""

from __future__ import annotations

from .api import Api
from .comum import Erro, Recursos


class GitHub(Api):
    nome = "GitHub"

    def __init__(self, rec: Recursos):
        super().__init__(rec)
        self.base_url = self.cfg.github_api
        self.segredo = self.cfg.github_segredo

    def cabecalhos(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "mcpires"}

    def repo(self, repo: str | None) -> str:
        r = repo or self.cfg.github_repo_padrao
        if not r or r.count("/") != 1:
            raise Erro("informe repo='dono/nome' (ou configure github.repo_padrao)")
        return r

    def url_graphql(self) -> str:
        api = self.cfg.github_api
        return api[: -len("/v3")] + "/graphql" if api.endswith("/api/v3") else api + "/graphql"
