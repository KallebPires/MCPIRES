import json
import os

import pytest

from tests.conftest import chamar

pytestmark = pytest.mark.anyio


def sessao(pasta, projeto, sid, mensagens):
    d = pasta / projeto
    d.mkdir(parents=True, exist_ok=True)
    with open(d / f"{sid}.jsonl", "w") as f:
        for ts, papel, conteudo in mensagens:
            f.write(json.dumps({"type": papel, "sessionId": sid, "timestamp": ts,
                                "message": {"role": papel, "content": conteudo}}) + "\n")
        f.write("linha quebrada que não é json\n")


@pytest.fixture
def sessoes(cfg):
    p = cfg.memoria_pasta
    sessao(p, "-home-eu-loja", "s1", [
        ("2026-09-01T10:00:00Z", "user", "como configuro o frete da loja?"),
        ("2026-09-01T10:01:00Z", "assistant", [{"type": "text", "text": "O frete usa a tabela dos Correios."}]),
    ])
    sessao(p, "-home-eu-infra", "s2", [
        ("2026-10-05T08:00:00Z", "user", "subir o Caddy com frete? não, com HTTPS"),
        ("2026-10-05T08:00:30Z", "assistant", [
            {"type": "tool_use", "name": "executar", "input": {"comando": "systemctl status caddy"}}]),
    ])
    return p


async def test_busca_sem_diferenciar_caixa(montar, sessoes):
    r = await chamar(montar(), "memoria_buscar", texto="FRETE")
    d = r.dados
    assert d["total"] == 3
    assert d["resultados"][0]["sessao"] == "s2"  # mais recente primeiro
    assert {x["papel"] for x in d["resultados"]} == {"user", "assistant"}
    assert "frete" in d["resultados"][-1]["trecho"].lower()


async def test_filtro_de_data_e_projeto(montar, sessoes):
    srv = montar()
    r = await chamar(srv, "memoria_buscar", texto="frete", desde="2026-10-01")
    assert [x["sessao"] for x in r.dados["resultados"]] == ["s2"]
    r = await chamar(srv, "memoria_buscar", texto="frete", ate="2026-09-01")
    assert {x["sessao"] for x in r.dados["resultados"]} == {"s1"}
    r = await chamar(srv, "memoria_buscar", texto="frete", projeto="loja")
    assert {x["projeto"] for x in r.dados["resultados"]} == {"-home-eu-loja"}
    r = await chamar(srv, "memoria_buscar", texto="systemctl")
    assert r.dados["total"] == 1 and "[ferramenta executar]" in r.dados["resultados"][0]["trecho"]
    assert (await chamar(srv, "memoria_buscar", texto="x", desde="ontem")).erro


async def test_desde_pula_arquivo_antigo_pelo_mtime(montar, sessoes):
    antigo = sessoes / "-home-eu-loja" / "s1.jsonl"
    os.utime(antigo, (1_700_000_000, 1_700_000_000))
    r = await chamar(montar(), "memoria_buscar", texto="frete", desde="2026-01-01")
    assert r.dados["arquivos_lidos"] == 1


async def test_ler_sessao(montar, sessoes):
    srv = montar()
    r = await chamar(srv, "memoria_sessao", sessao="s1")
    assert r.dados["total_mensagens"] == 2 and r.dados["mensagens"][1]["papel"] == "assistant"
    r = await chamar(srv, "memoria_sessao", sessao="s1", inicio=2, quantidade=1)
    assert len(r.dados["mensagens"]) == 1 and "Correios" in r.dados["mensagens"][0]["texto"]
    assert (await chamar(srv, "memoria_sessao", sessao="nao-existe")).erro
    assert (await chamar(srv, "memoria_sessao", sessao="../x")).erro


async def test_mascara_segredo_nas_sessoes(montar, cofre, cfg):
    cofre.gravar("GITHUB_TOKEN", "ghp_colado_sem_querer")
    sessao(cfg.memoria_pasta, "p", "s3", [("2026-10-01T00:00:00Z", "user", "meu token ghp_colado_sem_querer")])
    r = await chamar(montar(), "memoria_buscar", texto="meu token")
    assert "ghp_colado_sem_querer" not in r.texto
