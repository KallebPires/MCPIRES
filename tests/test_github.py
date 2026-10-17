import json

import httpx2
import pytest

from tests.conftest import chamar

pytestmark = pytest.mark.anyio

TOKEN = "github_pat_de_teste_123"


class GitHubFalso:
    """Roteia requisições para respostas prontas e guarda o que foi pedido."""

    def __init__(self):
        self.pedidos: list[httpx2.Request] = []
        self.rotas: dict[tuple[str, str], tuple[int, object]] = {}

    def rota(self, metodo, caminho, corpo, status=200):
        self.rotas[(metodo, caminho)] = (status, corpo)

    def __call__(self, req: httpx2.Request) -> httpx2.Response:
        self.pedidos.append(req)
        assert req.headers["authorization"] == f"Bearer {TOKEN}"
        chave = (req.method, req.url.path)
        if chave not in self.rotas:
            return httpx2.Response(404, json={"message": "Not Found"})
        status, corpo = self.rotas[chave]
        return httpx2.Response(status, json=corpo)

    def fabrica(self, **kw):
        return httpx2.AsyncClient(transport=httpx2.MockTransport(self), **kw)

    def metodos(self):
        return [(p.method, p.url.path) for p in self.pedidos]


def pr(numero=7, merged=False, state="open"):
    return {"number": numero, "title": "Arruma frete", "user": {"login": "eu"}, "state": state,
            "draft": False, "merged": merged, "mergeable": True, "mergeable_state": "clean",
            "head": {"ref": "frete", "sha": "abc123"}, "base": {"ref": "main"},
            "html_url": f"https://github.com/eu/loja/pull/{numero}", "node_id": "PR_node",
            "updated_at": "2026-10-09T00:00:00Z"}


@pytest.fixture
def gh(cofre, cfg):
    cofre.gravar("GITHUB_TOKEN", TOKEN)
    cfg.github_repo_padrao = "eu/loja"
    falso = GitHubFalso()
    falso.rota("GET", "/repos/eu/loja/pulls/7", pr())
    falso.rota("GET", "/repos/eu/loja/commits/abc123/check-runs", {"check_runs": [
        {"name": "testes", "status": "completed", "conclusion": "success", "html_url": "u"}]})
    falso.rota("GET", "/repos/eu/loja/commits/abc123/status", {"statuses": []})
    return falso


async def test_listar_prs(montar, gh):
    gh.rota("GET", "/repos/eu/loja/pulls", [pr(7), pr(8)])
    r = await chamar(montar(gh.fabrica), "github_prs")
    assert [p["numero"] for p in r.dados["prs"]] == [7, 8]
    assert gh.pedidos[0].url.params["state"] == "open"


async def test_ci_de_pr_e_de_commit(montar, gh):
    srv = montar(gh.fabrica)
    r = await chamar(srv, "github_ci", pr=7)
    assert r.dados["veredito"] == "verde" and r.dados["sha"] == "abc123"
    gh.rota("GET", "/repos/eu/loja/commits/def/check-runs", {"check_runs": [
        {"name": "a", "status": "completed", "conclusion": "failure"},
        {"name": "b", "status": "in_progress", "conclusion": None}]})
    gh.rota("GET", "/repos/eu/loja/commits/def/status", {"statuses": []})
    assert (await chamar(srv, "github_ci", commit="def")).dados["veredito"] == "vermelho"
    assert (await chamar(srv, "github_ci")).erro
    assert (await chamar(srv, "github_ci", pr=7, commit="x")).erro


async def test_merge_sem_confirmar_so_planeja(montar, gh):
    r = await chamar(montar(gh.fabrica), "github_merge", pr=7)
    assert r.dados["executado"] is False and r.dados["detalhes"]["ci"] == "verde"
    assert all(m != "PUT" for m, _ in gh.metodos())


async def test_merge_confirmado_fixa_o_sha(montar, gh):
    gh.rota("PUT", "/repos/eu/loja/pulls/7/merge", {"merged": True, "sha": "fff", "message": "ok"})
    r = await chamar(montar(gh.fabrica), "github_merge", pr=7, metodo="squash", confirmar=True)
    assert r.dados["executado"] is True and r.dados["merged"] is True
    put = [p for p in gh.pedidos if p.method == "PUT"][0]
    assert json.loads(put.content) == {"merge_method": "squash", "sha": "abc123"}


async def test_merge_de_pr_ja_mergeado_falha(montar, gh):
    gh.rota("GET", "/repos/eu/loja/pulls/7", pr(merged=True, state="closed"))
    assert (await chamar(montar(gh.fabrica), "github_merge", pr=7, confirmar=True)).erro


async def test_reverter_pr_via_graphql(montar, gh):
    gh.rota("GET", "/repos/eu/loja/pulls/7", pr(merged=True, state="closed"))
    srv = montar(gh.fabrica)
    r = await chamar(srv, "github_reverter_pr", pr=7)
    assert r.dados["executado"] is False
    gh.rota("POST", "/graphql", {"data": {"revertPullRequest": {"revertPullRequest": {
        "number": 9, "url": "https://github.com/eu/loja/pull/9"}}}})
    r = await chamar(srv, "github_reverter_pr", pr=7, confirmar=True)
    assert r.dados["pr_de_reversao"] == 9
    corpo = json.loads([p for p in gh.pedidos if p.method == "POST"][0].content)
    assert corpo["variables"] == {"id": "PR_node"}


async def test_issues_ler_criar_fechar(montar, gh):
    gh.rota("GET", "/repos/eu/loja/issues", [
        {"number": 1, "title": "bug", "state": "open", "labels": [{"name": "bug"}], "user": {"login": "a"},
         "html_url": "u1"},
        {"number": 2, "title": "pr", "state": "open", "labels": [], "user": {"login": "a"},
         "html_url": "u2", "pull_request": {}},
    ])
    gh.rota("GET", "/repos/eu/loja/issues/1", {"number": 1, "title": "bug", "state": "open", "body": "corpo",
                                               "labels": [], "html_url": "u1"})
    gh.rota("GET", "/repos/eu/loja/issues/1/comments", [{"user": {"login": "b"}, "body": "vi", "created_at": "x"}])
    gh.rota("POST", "/repos/eu/loja/issues", {"number": 3, "html_url": "u3"}, status=201)
    gh.rota("PATCH", "/repos/eu/loja/issues/3", {"number": 3, "state": "closed"})
    srv = montar(gh.fabrica)

    r = await chamar(srv, "github_issues", rotulos=["bug"])
    assert [i["numero"] for i in r.dados["issues"]] == [1]
    assert gh.pedidos[-1].url.params["labels"] == "bug"

    r = await chamar(srv, "github_issue_ler", numero=1)
    assert r.dados["corpo"] == "corpo" and r.dados["comentarios"][0]["autor"] == "b"

    r = await chamar(srv, "github_issue_criar", titulo="nova", corpo="texto")
    assert r.dados["executado"] is False and ("POST", "/repos/eu/loja/issues") not in gh.metodos()
    r = await chamar(srv, "github_issue_criar", titulo="nova", corpo="texto", rotulos=["x"], confirmar=True)
    assert r.dados["numero"] == 3
    assert json.loads(gh.pedidos[-1].content) == {"title": "nova", "body": "texto", "labels": ["x"]}

    assert (await chamar(srv, "github_issue_fechar", numero=3)).dados["executado"] is False
    r = await chamar(srv, "github_issue_fechar", numero=3, confirmar=True)
    assert r.dados["estado"] == "closed"
    assert json.loads(gh.pedidos[-1].content) == {"state": "closed"}


async def test_erros_nao_vazam_token(montar, gh, cofre):
    srv = montar(gh.fabrica)
    r = await chamar(srv, "github_issue_ler", numero=404)
    assert r.erro and "404" in r.texto and TOKEN not in r.texto
    assert (await chamar(srv, "github_prs", repo="sem-barra")).erro
    cofre.remover("GITHUB_TOKEN")
    r = await chamar(srv, "github_prs")
    assert r.erro and "GITHUB_TOKEN" in r.texto
