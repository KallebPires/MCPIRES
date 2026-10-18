from datetime import datetime, timedelta, timezone

import pytest

from mcpires.ferramentas.metricas import mediana, minutos_da_execucao, minutos_de_tempo, tipo_do_pr
from tests.conftest import chamar
from tests.test_github import TOKEN, GitHubFalso

pytestmark = pytest.mark.anyio


def iso(delta_h: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=delta_h)).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_tempo_soma_minutos_e_horas_com_virgula():
    assert minutos_de_tempo("/tempo 25m confirmei preços") == 25
    assert minutos_de_tempo("/tempo 1,5h ajustei fotos\n/tempo 10 min ligação") == 100
    assert minutos_de_tempo("gastei uns 20m nisso") == 0  # só conta o comando, não texto solto


def test_execucao_em_andamento_nao_conta_minutos():
    assert minutos_da_execucao({"status": "in_progress", "run_started_at": iso(1), "updated_at": iso(0)}) == 0
    assert round(minutos_da_execucao({"status": "completed", "run_started_at": iso(1), "updated_at": iso(0.5)})) == 30


def test_tipo_do_pr_pelo_prefixo_da_branch():
    assert [tipo_do_pr(r) for r in ("site/x", "ajuste/x-3", "claude/issue-4", "main")] == ["site", "ajuste", "agente", "outro"]
    assert mediana([]) is None and mediana([1, 3, 10]) == 3


async def test_painel_junta_pedidos_entregas_actions_e_tempo_humano(montar, cofre, cfg):
    cofre.gravar("GITHUB_TOKEN", TOKEN)
    cfg.github_repo_padrao = "eu/loja"
    gh = GitHubFalso()
    gh.rota("GET", "/repos/eu/loja/issues", [
        {"number": 5, "created_at": iso(10)},
        {"number": 6, "created_at": iso(24 * 90)},  # fora da janela de 30 dias
    ])
    gh.rota("GET", "/repos/eu/loja/issues/5/comments", [{"body": "Pronto: https://x/pull/9", "created_at": iso(8)}])
    gh.rota("GET", "/repos/eu/loja/pulls", [
        {"merged_at": iso(5), "head": {"ref": "site/x"}},
        {"merged_at": iso(4), "head": {"ref": "ajuste/x-2"}},
        {"merged_at": None, "head": {"ref": "ajuste/x-3"}},
    ])
    gh.rota("GET", "/repos/eu/loja/actions/runs", {"workflow_runs": [
        {"name": "pedido-site", "status": "completed", "run_started_at": iso(2), "updated_at": iso(1.75)},
        {"name": "monitor", "status": "completed", "run_started_at": iso(3), "updated_at": iso(2.95)},
    ]})
    gh.rota("GET", "/repos/eu/loja/issues/comments", [{"body": "/tempo 40m confirmei dados com o cliente"}])
    r = await chamar(montar(http=gh.fabrica), "factory_metricas", dias=30)
    d = r.dados
    assert d["pedidos_de_site"] == 1
    assert d["horas_do_pedido_ao_pr"] == {"mediana": 2.0, "medidos": 1}
    assert d["entregues"] == {"site": 1, "ajuste": 1}
    assert d["minutos_actions"]["por_workflow"] == {"monitor": 3, "pedido-site": 15}
    assert d["minutos_humanos"] == 40 and d["minutos_humanos_por_site"] == 40
