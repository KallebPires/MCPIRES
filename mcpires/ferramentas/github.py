"""GitHub (REST + um GraphQL para reverter PR). Token fine-grained vem do cofre.

Merge, reverter, criar e fechar issue mudam algo fora da máquina: só agem com
confirmar=True. Sem isso devolvem o plano.
"""

from __future__ import annotations

from typing import Any, Literal

import httpx2
from mcp.server.mcpserver import MCPServer

from ..cofre import ErroCofre
from ..comum import Erro, Recursos, plano

TEMPO = 30.0


def resumo_ci(check_runs: list[dict], status: dict) -> dict:
    """Junta check-runs (Actions) e statuses antigos num veredito: verde, vermelho ou pendente."""
    checks = [{"nome": c.get("name"), "estado": c.get("status"), "conclusao": c.get("conclusion"),
               "link": c.get("html_url")} for c in check_runs]
    statuses = [{"nome": s.get("context"), "estado": s.get("state"), "link": s.get("target_url")}
                for s in status.get("statuses", [])]
    ruins = {"failure", "timed_out", "cancelled", "action_required", "startup_failure", "error"}
    if any(c["conclusao"] in ruins for c in checks) or any(s["estado"] in ("failure", "error") for s in statuses):
        veredito = "vermelho"
    elif any(c["estado"] != "completed" for c in checks) or any(s["estado"] == "pending" for s in statuses):
        veredito = "pendente"
    elif checks or statuses:
        veredito = "verde"
    else:
        veredito = "sem_ci"
    return {"veredito": veredito, "checks": checks, "statuses": statuses}


def registrar(srv: MCPServer, rec: Recursos) -> None:
    cfg = rec.cfg
    fabrica = rec.http or httpx2.AsyncClient

    def _repo(repo: str | None) -> str:
        r = repo or cfg.github_repo_padrao
        if not r or r.count("/") != 1:
            raise Erro("informe repo='dono/nome' (ou configure github.repo_padrao)")
        return r

    def _cliente() -> Any:
        try:
            token = rec.cofre.obter(cfg.github_segredo)
        except ErroCofre:
            raise Erro(f"segredo {cfg.github_segredo} ausente; grave com: mcpires segredo gravar "
                       f"{cfg.github_segredo}") from None
        return fabrica(
            base_url=cfg.github_api,
            timeout=TEMPO,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                     "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "mcpires"},
        )

    async def _pedir(metodo: str, caminho: str, **kw: Any) -> Any:
        async with _cliente() as c:
            r = await c.request(metodo, caminho, **kw)
        if r.status_code >= 400:
            try:
                msg = r.json().get("message", "")
            except ValueError:
                msg = r.text[:200]
            raise Erro(f"GitHub respondeu {r.status_code} em {metodo} {caminho}: {msg}")
        return r.json() if r.content else {}

    def _url_graphql() -> str:
        api = cfg.github_api
        return api[: -len("/v3")] + "/graphql" if api.endswith("/api/v3") else api + "/graphql"

    async def _ci(repo: str, sha: str) -> dict[str, Any]:
        runs = await _pedir("GET", f"/repos/{repo}/commits/{sha}/check-runs", params={"per_page": 100})
        status = await _pedir("GET", f"/repos/{repo}/commits/{sha}/status")
        return resumo_ci(runs.get("check_runs", []), status)

    def _pr_curto(p: dict) -> dict[str, Any]:
        return {"numero": p["number"], "titulo": p["title"], "autor": (p.get("user") or {}).get("login"),
                "estado": p["state"], "rascunho": p.get("draft", False),
                "ramo": p["head"]["ref"], "base": p["base"]["ref"], "sha": p["head"]["sha"],
                "link": p["html_url"], "atualizado": p.get("updated_at")}

    @srv.tool()
    async def github_prs(repo: str | None = None, estado: Literal["open", "closed", "all"] = "open",
                         limite: int = 30) -> dict[str, Any]:
        """Lista pull requests de um repo (dono/nome)."""
        r = _repo(repo)
        prs = await _pedir("GET", f"/repos/{r}/pulls",
                           params={"state": estado, "per_page": min(limite, 100), "sort": "updated",
                                   "direction": "desc"})
        return {"repo": r, "prs": [_pr_curto(p) for p in prs[:limite]]}

    @srv.tool()
    async def github_ci(repo: str | None = None, pr: int | None = None, commit: str | None = None) -> dict[str, Any]:
        """Estado do CI de um PR (pelo commit mais novo) ou de um commit (sha ou ramo)."""
        r = _repo(repo)
        if (pr is None) == (commit is None):
            raise Erro("informe pr OU commit")
        sha = commit
        if pr is not None:
            sha = (await _pedir("GET", f"/repos/{r}/pulls/{pr}"))["head"]["sha"]
        return {"repo": r, "sha": sha, **(await _ci(r, sha))}

    @srv.tool()
    async def github_merge(pr: int, repo: str | None = None,
                           metodo: Literal["merge", "squash", "rebase"] = "squash",
                           confirmar: bool = False) -> dict[str, Any]:
        """Faz merge de um PR. Sem confirmar=True só mostra o que faria (e o estado do CI).

        O merge fixa o sha visto agora: se alguém empurrar depois, o GitHub recusa.
        Inversa: github_reverter_pr.
        """
        r = _repo(repo)
        p = await _pedir("GET", f"/repos/{r}/pulls/{pr}")
        if p.get("merged"):
            raise Erro(f"PR {pr} já foi mergeado")
        if p["state"] != "open":
            raise Erro(f"PR {pr} está {p['state']}")
        ci = await _ci(r, p["head"]["sha"])
        if not confirmar:
            return plano(f"merge ({metodo}) do PR {pr} em {r}: {p['title']}",
                         pr=_pr_curto(p), mergeable=p.get("mergeable"),
                         estado_merge=p.get("mergeable_state"), ci=ci["veredito"])
        res = await _pedir("PUT", f"/repos/{r}/pulls/{pr}/merge",
                           json={"merge_method": metodo, "sha": p["head"]["sha"]})
        return {"executado": True, "merged": res.get("merged", False), "sha": res.get("sha"),
                "mensagem": res.get("message"), "ci_no_momento": ci["veredito"]}

    @srv.tool()
    async def github_reverter_pr(pr: int, repo: str | None = None, confirmar: bool = False) -> dict[str, Any]:
        """Abre um PR que reverte um PR já mergeado (inversa do merge). Exige confirmar=True."""
        r = _repo(repo)
        p = await _pedir("GET", f"/repos/{r}/pulls/{pr}")
        if not p.get("merged"):
            raise Erro(f"PR {pr} não foi mergeado; nada a reverter")
        if not confirmar:
            return plano(f"abrir PR revertendo o PR {pr} em {r}: {p['title']}", pr=_pr_curto(p))
        consulta = ("mutation($id: ID!) { revertPullRequest(input: {pullRequestId: $id}) "
                    "{ revertPullRequest { number url } } }")
        res = await _pedir("POST", _url_graphql(), json={"query": consulta, "variables": {"id": p["node_id"]}})
        if res.get("errors"):
            raise Erro("GraphQL: " + "; ".join(e.get("message", "") for e in res["errors"]))
        novo = res["data"]["revertPullRequest"]["revertPullRequest"]
        return {"executado": True, "pr_de_reversao": novo["number"], "link": novo["url"]}

    @srv.tool()
    async def github_issues(repo: str | None = None, estado: Literal["open", "closed", "all"] = "open",
                            rotulos: list[str] | None = None, limite: int = 30) -> dict[str, Any]:
        """Lista issues (sem PRs) de um repo."""
        r = _repo(repo)
        params: dict[str, Any] = {"state": estado, "per_page": min(limite, 100)}
        if rotulos:
            params["labels"] = ",".join(rotulos)
        itens = await _pedir("GET", f"/repos/{r}/issues", params=params)
        issues = [{"numero": i["number"], "titulo": i["title"], "estado": i["state"],
                   "rotulos": [lb["name"] for lb in i.get("labels", [])],
                   "autor": (i.get("user") or {}).get("login"), "link": i["html_url"]}
                  for i in itens if "pull_request" not in i]
        return {"repo": r, "issues": issues[:limite]}

    @srv.tool()
    async def github_issue_ler(numero: int, repo: str | None = None) -> dict[str, Any]:
        """Lê uma issue com os comentários."""
        r = _repo(repo)
        i = await _pedir("GET", f"/repos/{r}/issues/{numero}")
        comentarios = await _pedir("GET", f"/repos/{r}/issues/{numero}/comments", params={"per_page": 100})
        return {"numero": i["number"], "titulo": i["title"], "estado": i["state"], "corpo": i.get("body") or "",
                "rotulos": [lb["name"] for lb in i.get("labels", [])], "link": i["html_url"],
                "comentarios": [{"autor": (c.get("user") or {}).get("login"), "data": c.get("created_at"),
                                 "corpo": c.get("body") or ""} for c in comentarios]}

    @srv.tool()
    async def github_issue_criar(titulo: str, corpo: str = "", rotulos: list[str] | None = None,
                                 repo: str | None = None, confirmar: bool = False) -> dict[str, Any]:
        """Cria uma issue. Sem confirmar=True só mostra o que faria. Inversa: github_issue_fechar."""
        r = _repo(repo)
        dados = {"title": titulo, "body": corpo, "labels": rotulos or []}
        if not confirmar:
            return plano(f"criar issue em {r}: {titulo}", rotulos=rotulos or [], tamanho_corpo=len(corpo))
        i = await _pedir("POST", f"/repos/{r}/issues", json=dados)
        return {"executado": True, "numero": i["number"], "link": i["html_url"]}

    @srv.tool()
    async def github_issue_fechar(numero: int, repo: str | None = None, reabrir: bool = False,
                                  confirmar: bool = False) -> dict[str, Any]:
        """Fecha (ou reabre, com reabrir=True) uma issue. Exige confirmar=True."""
        r = _repo(repo)
        estado = "open" if reabrir else "closed"
        if not confirmar:
            return plano(f"{'reabrir' if reabrir else 'fechar'} issue {numero} em {r}")
        i = await _pedir("PATCH", f"/repos/{r}/issues/{numero}", json={"state": estado})
        return {"executado": True, "numero": i["number"], "estado": i["state"]}
