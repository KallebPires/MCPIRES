import os
import time

import pytest

from mcpires.ferramentas import maquina
from tests.conftest import chamar

pytestmark = pytest.mark.anyio


# ------------------------------------------------------------ executar

async def test_executar_codigo_e_pasta(montar, cfg, tmp_path):
    r = await chamar(montar(), "executar", comando="pwd; echo erro >&2; exit 3")
    assert not r.erro
    assert r.dados["codigo"] == 3
    assert str(cfg.pasta_padrao) in r.dados["saida"] and "erro" in r.dados["saida"]
    r = await chamar(montar(), "executar", comando="pwd", pasta=str(tmp_path))
    assert r.dados["saida"].strip() == str(tmp_path)


async def test_executar_valida_argumentos(montar):
    assert (await chamar(montar(), "executar", comando="true", tempo_limite=901)).erro
    assert (await chamar(montar(), "executar", comando="true", tempo_limite=0)).erro
    assert (await chamar(montar(), "executar", comando="true", pasta="/nao/existe")).erro


async def test_executar_corta_mantendo_o_fim(montar):
    r = await chamar(montar(), "executar",
                     comando="for i in $(seq 1 30000); do echo linha-$i; done")
    d = r.dados
    assert d["cortado"] is True
    assert d["bytes_totais"] > 60_000
    assert len(d["saida"].encode()) <= 60_000
    assert d["saida"].rstrip().endswith("linha-30000")
    assert "linha-1\n" not in d["saida"]


async def test_executar_timeout_mata_o_grupo(montar, tmp_path):
    pidfile = tmp_path / "neto.pid"
    inicio = time.monotonic()
    r = await chamar(montar(), "executar", tempo_limite=1,
                     comando=f"sleep 60 & echo $! > {pidfile}; sleep 60")
    assert r.dados["tempo_esgotado"] is True
    assert time.monotonic() - inicio < 15
    neto = int(pidfile.read_text())
    time.sleep(0.2)
    with pytest.raises(ProcessLookupError):
        os.kill(neto, 0)


async def test_executar_segredo_por_env_e_mascarado(montar, cofre):
    cofre.gravar("API_TOKEN", "valor-muito-secreto-42")
    r = await chamar(montar(), "executar", comando='echo "tam=${#API_TOKEN} v=$API_TOKEN"',
                     segredos=["API_TOKEN"])
    assert "tam=22" in r.dados["saida"]
    assert "valor-muito-secreto-42" not in r.dados["saida"] and "***" in r.dados["saida"]
    r = await chamar(montar(), "executar", comando="true", segredos=["NAO_EXISTE"])
    assert r.erro and "NAO_EXISTE" in r.texto


async def test_executar_mascara_mesmo_sem_pedir(montar, cofre, cfg):
    cofre.gravar("OUTRO", "nao-pode-vazar-99")
    r = await chamar(montar(), "executar", comando=f"cat {cfg.cofre_pasta}/OUTRO")
    assert "nao-pode-vazar-99" not in r.dados["saida"]


# ------------------------------------------------------------ arquivos

async def test_escrever_ler_com_faixa(montar, cfg):
    srv = montar()
    texto = "\n".join(f"l{i}" for i in range(1, 11)) + "\n"
    r = await chamar(srv, "escrever_arquivo", caminho="sub/a.txt", conteudo=texto)
    assert r.dados["criado"] is True and (cfg.pasta_padrao / "sub/a.txt").read_text() == texto
    r = await chamar(srv, "ler_arquivo", caminho="sub/a.txt", inicio=3, quantidade=2)
    assert r.dados["linhas"] == "l3\nl4" and r.dados["total_linhas"] == 10
    await chamar(srv, "escrever_arquivo", caminho="sub/a.txt", conteudo="l11\n", modo="acrescentar")
    r = await chamar(srv, "ler_arquivo", caminho="sub/a.txt", inicio=11)
    assert r.dados["linhas"] == "l11"
    r = await chamar(srv, "escrever_arquivo", caminho="sub/a.txt", conteudo="novo")
    assert r.dados["criado"] is False and (cfg.pasta_padrao / "sub/a.txt").read_text() == "novo"


async def test_arquivos_do_cofre_sao_bloqueados(montar, cofre, cfg):
    cofre.gravar("X_Y", "segredo-qualquer")
    srv = montar()
    assert (await chamar(srv, "ler_arquivo", caminho=str(cfg.cofre_pasta / "X_Y"))).erro
    assert (await chamar(srv, "escrever_arquivo", caminho=str(cfg.cofre_pasta / "Z"), conteudo="a")).erro
    assert (await chamar(srv, "listar_pasta", caminho=str(cfg.cofre_pasta))).erro
    cfg.tokens.parent.mkdir(parents=True, exist_ok=True)
    cfg.tokens.write_text("{}")
    assert (await chamar(srv, "ler_arquivo", caminho=str(cfg.tokens))).erro


async def test_apagar_vai_para_lixeira(montar, cfg):
    alvo = cfg.pasta_padrao / "lixo.txt"
    alvo.write_text("x")
    r = await chamar(montar(), "apagar_arquivo", caminho=str(alvo))
    assert not alvo.exists()
    assert open(r.dados["na_lixeira"]).read() == "x"
    assert (await chamar(montar(), "apagar_arquivo", caminho=str(alvo))).erro


async def test_listar_pasta(montar, cfg):
    (cfg.pasta_padrao / "b.txt").write_text("123")
    (cfg.pasta_padrao / "a").mkdir()
    (cfg.pasta_padrao / ".oculto").write_text("")
    r = await chamar(montar(), "listar_pasta")
    nomes = [(i["nome"], i["tipo"]) for i in r.dados["itens"]]
    assert nomes == [("a", "pasta"), ("b.txt", "arquivo")]
    r = await chamar(montar(), "listar_pasta", ocultos=True)
    assert ".oculto" in [i["nome"] for i in r.dados["itens"]]


# ------------------------------------------------------------ saúde e segredos

async def test_saude_com_proc_falso(montar, cfg, tmp_path, monkeypatch):
    proc = tmp_path / "proc"
    proc.mkdir()
    (proc / "stat").write_text("cpu  100 0 100 800 0 0 0 0 0 0\n")
    (proc / "meminfo").write_text("MemTotal: 1000 kB\nMemAvailable: 250 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n")
    (proc / "uptime").write_text("3600.5 100.0\n")
    (proc / "loadavg").write_text("0.50 0.40 0.30 1/100 999\n")
    monkeypatch.setattr(maquina, "PROC", proc)
    monkeypatch.setattr(maquina, "estado_servico", lambda s: "active" if s == "caddy" else "failed")
    cfg.servicos = ["caddy", "mcpires"]
    r = await chamar(montar(), "saude")
    d = r.dados
    assert d["memoria"]["total"] == 1_024_000 and d["memoria"]["uso_pct"] == 75.0
    assert d["uptime_s"] == 3600.5 and d["carga"] == [0.5, 0.4, 0.3]
    assert d["servicos"] == {"caddy": "active", "mcpires": "failed"}
    assert d["tudo_de_pe"] is False
    assert d["discos"][0]["ponto"] == "/" and d["discos"][0]["total"] > 0


async def test_segredos_lista_so_nomes(montar, cofre):
    cofre.gravar("GITHUB_TOKEN", "ghp_nao_aparece_nunca")
    r = await chamar(montar(), "segredos")
    assert r.dados["nomes"] == ["GITHUB_TOKEN"]
    assert "ghp_nao_aparece_nunca" not in r.texto


async def test_segredo_partido_no_corte_da_saida_nao_vaza(montar, cofre):
    # o segredo atravessa a borda dos 60 kB: cortar antes de mascarar
    # devolvia o final dele em claro
    segredo = "S" * 40 + "FIMDOSEGREDO"
    cofre.gravar("API_TOKEN", segredo)
    cauda = 60_000 - 20
    r = await chamar(montar(), "executar",
                     comando=f'printf "%s" "$API_TOKEN"; head -c {cauda} /dev/zero | tr "\\0" a',
                     segredos=["API_TOKEN"])
    assert r.dados["cortado"] is True
    assert "FIMDOSEGREDO" not in r.dados["saida"]
    assert len(r.dados["saida"].encode()) <= 60_000
