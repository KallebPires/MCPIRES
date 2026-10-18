import json
import shutil
import subprocess
from pathlib import Path

import pytest

from mcpires.ferramentas.factory import corpo_pedido
from tests.conftest import chamar
from tests.test_github import TOKEN, GitHubFalso

pytestmark = pytest.mark.anyio
RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture
def gh(cofre, cfg):
    cofre.gravar("GITHUB_TOKEN", TOKEN)
    cfg.github_repo_padrao = "eu/loja"
    return GitHubFalso()


def corpo_enviado(gh):
    return json.loads(gh.pedidos[-1].content)


async def test_despachar_sem_confirmar_so_mostra_o_plano(montar, gh):
    r = await chamar(montar(http=gh.fabrica), "agente_despachar",
                     objetivo="Trocar o texto do rodapé", aceite="npm test passa")
    assert r.dados["executado"] is False
    assert gh.pedidos == []


async def test_despachar_cria_issue_com_etiqueta_agente(montar, gh):
    gh.rota("POST", "/repos/eu/loja/issues", {"number": 12, "html_url": "https://x/12"}, status=201)
    r = await chamar(montar(http=gh.fabrica), "agente_despachar", objetivo="Trocar o texto do rodapé",
                     aceite="npm test passa", arquivos=["fabrica/moldes/servico-local/index.liquid"], confirmar=True)
    assert r.dados["numero"] == 12
    enviado = corpo_enviado(gh)
    assert enviado["labels"] == ["agente"]
    assert "Aceite: npm test passa" in enviado["body"]


async def test_despachar_sem_aceite_e_recusado(montar, gh):
    r = await chamar(montar(http=gh.fabrica), "agente_despachar", objetivo="Melhorar tudo no site", aceite="")
    assert r.erro and "aceite" in r.texto


async def test_pedir_site_cria_issue_pedido_site(montar, gh):
    gh.rota("POST", "/repos/eu/loja/issues", {"number": 30, "html_url": "https://x/30"}, status=201)
    r = await chamar(montar(http=gh.fabrica), "site_pedir", nome="Clínica Fisio Ação", ramo="fisioterapia",
                     cidade="Joinville", uf="sc", whatsapp="(47) 99999-0000", servicos="Fisio", confirmar=True)
    assert r.dados["numero"] == 30
    enviado = corpo_enviado(gh)
    assert enviado["labels"] == ["pedido-site"]
    assert "### UF\n\nSC" in enviado["body"]


async def test_pedir_site_com_uf_invalida_e_recusado(montar, gh):
    r = await chamar(montar(http=gh.fabrica), "site_pedir", nome="X Y Z", ramo="r", cidade="c", uf="XX",
                     whatsapp="47999990000", servicos="s")
    assert r.erro and "uf" in r.texto


@pytest.mark.skipif(shutil.which("node") is None, reason="sem Node")
def test_corpo_do_pedido_e_lido_pela_fabrica_com_o_mesmo_slug(tmp_path):
    # Contrato entre as duas pontas: o MCP (Python) escreve, a fábrica (Node) lê.
    corpo = corpo_pedido({"nome": "Clínica Fisio Ação", "ramo": "fisioterapia", "cidade": "Joinville",
                          "uf": "SC", "whatsapp": "(47) 99999-0000", "servicos": "Fisio"})
    arq = tmp_path / "corpo.md"
    arq.write_text(corpo, encoding="utf-8")
    p = subprocess.run(["node", "bin/fabrica.mjs", "briefing", str(arq), "--json"], cwd=RAIZ / "fabrica",
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    dados = json.loads(p.stdout)
    assert dados["slug"] == "clinica-fisio-acao"
    assert dados["campos"]["uf"] == "SC" and "endereco" not in dados["campos"]


async def test_quadro_junta_issues_execucoes_e_prs(montar, gh):
    gh.rota("GET", "/repos/eu/loja/issues", [{"number": 3, "title": "Site: X", "html_url": "u", "updated_at": "t"}])
    gh.rota("GET", "/repos/eu/loja/actions/runs", {"workflow_runs": [
        {"name": "pedido-site", "status": "in_progress", "conclusion": None, "html_url": "r1"},
        {"name": "outro", "status": "completed", "conclusion": "failure"},
        {"name": "agente", "status": "completed", "conclusion": "failure", "html_url": "r2"}]})
    gh.rota("GET", "/repos/eu/loja/pulls", [{"number": 4, "title": "Site: X", "head": {"ref": "site/x"}, "html_url": "p"}])
    r = await chamar(montar(http=gh.fabrica), "quadro")
    assert r.dados["resumo"]["rodando"] == 1
    assert r.dados["resumo"]["falhas_recentes"] == 1  # "outro" não é workflow da factory
    assert r.dados["resumo"]["prs_abertos"] == 1


async def test_preparar_cria_so_as_etiquetas_que_faltam(montar, gh):
    gh.rota("GET", "/repos/eu/loja/labels/agente", {"name": "agente"})
    gh.rota("POST", "/repos/eu/loja/labels", {"name": "ok"}, status=201)
    r = await chamar(montar(http=gh.fabrica), "factory_preparar", confirmar=True)
    assert sorted(r.dados["etiquetas_criadas"]) == ["ajuste", "humano", "pedido-site"]
    assert "ausente" in r.dados["segredo_claude"]


async def test_fabrica_sem_pasta_configurada_e_recusada(montar):
    r = await chamar(montar(), "fabrica", acao="validar", alvo="demo")
    assert r.erro and "fabrica.pasta" in r.texto


@pytest.mark.skipif(shutil.which("node") is None, reason="sem Node")
async def test_fabrica_roda_a_cli_e_devolve_o_codigo(montar, cfg):
    cfg.fabrica_pasta = RAIZ / "fabrica"
    r = await chamar(montar(cfg_=cfg), "fabrica", acao="validar", alvo="nao-existe")
    assert r.dados["codigo"] == 2 and r.dados["ok"] is False
    assert r.dados["resultado"]["erro"] == "uso"


async def test_fabrica_recusa_alvo_que_nao_e_slug(montar, cfg):
    cfg.fabrica_pasta = RAIZ / "fabrica"
    r = await chamar(montar(cfg_=cfg), "fabrica", acao="build", alvo="../../etc")
    assert r.erro and "slug" in r.texto
