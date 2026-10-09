import subprocess
from pathlib import Path

import pytest

from mcpires.ferramentas import areas
from tests.conftest import chamar

pytestmark = pytest.mark.anyio


def g(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd,
                          check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, cfg):
    r = tmp_path / "repo"
    r.mkdir()
    g(r, "init", "-q", "-b", "main")
    (r / "README").write_text("oi\n")
    g(r, "add", ".")
    g(r, "commit", "-qm", "inicial")
    cfg.repos = {"proj": r}
    return r


async def test_criar_listar_derrubar_com_backup(montar, cfg, repo, tmp_path):
    srv = montar()
    r = await chamar(srv, "area_criar", repo="proj", nome="tarefa-1")
    assert not r.erro, r.texto
    area = Path(r.dados["caminho"])
    assert (area / "README").exists() and r.dados["ramo"] == "area/tarefa-1"

    (area / "novo.txt").write_text("trabalho não commitado\n")
    r = await chamar(srv, "area_listar")
    assert r.dados["areas"][0]["nome"] == "tarefa-1" and r.dados["areas"][0]["sujo"] is True

    r = await chamar(srv, "area_derrubar", repo="proj", nome="tarefa-1")
    assert not r.erro, r.texto
    d = r.dados
    assert not area.exists()
    assert d["commit_de_backup_criado"] is True
    bundle = Path(d["backup"])
    assert bundle.is_file() and bundle.parent.parent == cfg.backups

    # o backup restaura o trabalho não commitado
    restaurado = tmp_path / "restaurado"
    subprocess.run(["git", "clone", "-q", str(bundle), str(restaurado)], check=True)
    assert (restaurado / "novo.txt").read_text() == "trabalho não commitado\n"
    assert (await chamar(srv, "area_listar")).dados["areas"] == []


async def test_derrubar_nao_remove_se_backup_falhar(montar, repo, monkeypatch):
    srv = montar()
    r = await chamar(srv, "area_criar", repo="proj", nome="t2")
    area = Path(r.dados["caminho"])
    git_original = areas.git

    def git_quebrado(args, cwd, checar=True):
        if args[:2] == ["bundle", "verify"]:
            return subprocess.CompletedProcess(args, 1, "", "corrompido")
        return git_original(args, cwd, checar)

    monkeypatch.setattr(areas, "git", git_quebrado)
    r = await chamar(srv, "area_derrubar", repo="proj", nome="t2")
    assert r.erro and "NÃO verificado" in r.texto
    assert area.exists()


async def test_erros_de_entrada(montar, repo):
    srv = montar()
    assert (await chamar(srv, "area_criar", repo="nao", nome="x")).erro
    assert (await chamar(srv, "area_criar", repo="proj", nome="../fora")).erro
    assert (await chamar(srv, "area_derrubar", repo="proj", nome="inexistente")).erro
    await chamar(srv, "area_criar", repo="proj", nome="dup")
    assert (await chamar(srv, "area_criar", repo="proj", nome="dup")).erro


async def test_limpeza_so_mede(montar, cfg, repo):
    srv = montar()
    limpa = Path((await chamar(srv, "area_criar", repo="proj", nome="limpa")).dados["caminho"])
    suja = Path((await chamar(srv, "area_criar", repo="proj", nome="suja")).dados["caminho"])
    (suja / "x.txt").write_text("x")
    com_commit = Path((await chamar(srv, "area_criar", repo="proj", nome="adiante")).dados["caminho"])
    (com_commit / "y.txt").write_text("y")
    g(com_commit, "add", ".")
    g(com_commit, "commit", "-qm", "commit só na área")

    r = await chamar(srv, "limpeza")
    assert not r.erro, r.texto
    por_nome = {i["nome"]: i for i in r.dados["itens"] if i["tipo"] == "area"}
    assert por_nome["limpa"]["sem_perda"] is True
    assert por_nome["suja"]["sem_perda"] is False
    assert por_nome["adiante"]["sem_perda"] is False
    assert r.dados["recuperavel_sem_perda_bytes"] >= por_nome["limpa"]["bytes"] > 0
    assert limpa.exists() and suja.exists() and com_commit.exists()


async def test_limpeza_reconhece_backup_redundante(montar, cfg, repo):
    srv = montar()
    await chamar(srv, "area_criar", repo="proj", nome="b1")
    await chamar(srv, "area_derrubar", repo="proj", nome="b1")  # ramo area/b1 continua
    r = await chamar(srv, "limpeza")
    backups = [i for i in r.dados["itens"] if i["tipo"] == "backup"]
    assert len(backups) == 1 and backups[0]["sem_perda"] is True
    assert Path(backups[0]["arquivo"]).exists()
