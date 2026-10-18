"""Áreas de trabalho isoladas (git worktree) e medição de limpeza.

Derrubar uma área só acontece depois de um backup verificado:
  1. mudanças não commitadas viram um commit de backup no ramo da área;
  2. `git bundle create` com o HEAD da área;
  3. `git bundle verify` + conferência de que o bundle aponta para o mesmo commit;
  4. só então `git worktree remove`.
"""

from __future__ import annotations

import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from ..comum import Erro, Recursos

NOME_AREA = re.compile(r"^[a-z0-9][a-z0-9._-]{0,59}$")
PREFIXO_RAMO = "area/"
IDENTIDADE = ["-c", "user.name=mcpires", "-c", "user.email=mcpires@localhost"]


def git(args: list[str], cwd: Path, checar: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, timeout=600)
    if checar and r.returncode != 0:
        raise Erro(f"git {args[0]} falhou: {(r.stderr or r.stdout).strip()[:500]}")
    return r


def tamanho(caminho: Path) -> int:
    total = 0
    for raiz, _pastas, arquivos in os.walk(caminho):
        for a in arquivos:
            try:
                total += os.lstat(os.path.join(raiz, a)).st_size
            except OSError:
                pass
    return total


def worktrees(repo: Path) -> list[dict]:
    saida = git(["worktree", "list", "--porcelain"], repo).stdout
    itens, atual = [], {}
    for linha in saida.splitlines() + [""]:
        if not linha:
            if atual:
                itens.append(atual)
            atual = {}
            continue
        chave, _, valor = linha.partition(" ")
        atual[chave] = valor or True
    return itens


def ramo_principal(repo: Path) -> str:
    r = git(["symbolic-ref", "--short", "refs/remotes/origin/HEAD"], repo, checar=False)
    if r.returncode == 0 and r.stdout.strip():
        return r.stdout.strip()
    for candidato in ("main", "master"):
        if git(["rev-parse", "--verify", "--quiet", candidato], repo, checar=False).returncode == 0:
            return candidato
    return "HEAD"


def registrar(srv: MCPServer, rec: Recursos) -> None:
    cfg = rec.cfg

    def _repo(nome: str) -> Path:
        if nome not in cfg.repos:
            conhecidos = ", ".join(sorted(cfg.repos)) or "nenhum (configure [areas.repos])"
            raise Erro(f"repo desconhecido: {nome}. Conhecidos: {conhecidos}")
        return cfg.repos[nome]

    def _area(repo: str, nome: str) -> Path:
        if not NOME_AREA.match(nome):
            raise Erro("nome de área inválido (minúsculas, dígitos, . _ -)")
        return cfg.areas_raiz / repo / nome

    def _areas_do_repo(repo: str) -> list[dict]:
        raiz = (cfg.areas_raiz / repo).resolve()
        saida = []
        for wt in worktrees(_repo(repo)):
            caminho = Path(wt["worktree"]).resolve()
            if raiz in caminho.parents:
                saida.append(wt | {"caminho": caminho, "nome": caminho.name})
        return saida

    @srv.tool()
    def area_criar(repo: str, nome: str, base: str = "HEAD") -> dict[str, Any]:
        """Cria uma área isolada (git worktree) com ramo próprio `area/<nome>`. Inversa: area_derrubar."""
        r = _repo(repo)
        destino = _area(repo, nome)
        if destino.exists():
            raise Erro(f"área já existe: {destino}")
        destino.parent.mkdir(parents=True, exist_ok=True)
        git(["worktree", "add", "-b", PREFIXO_RAMO + nome, str(destino), base], r)
        commit = git(["rev-parse", "HEAD"], destino).stdout.strip()
        return {"caminho": str(destino), "ramo": PREFIXO_RAMO + nome, "commit": commit}

    @srv.tool()
    def area_listar(repo: str | None = None) -> dict[str, Any]:
        """Lista as áreas de trabalho (de um repo ou de todos), com ramo e se há mudança não salva."""
        saida = []
        for nome_repo in ([repo] if repo else sorted(cfg.repos)):
            for wt in _areas_do_repo(nome_repo):
                sujo = bool(git(["status", "--porcelain"], wt["caminho"]).stdout.strip())
                saida.append({"repo": nome_repo, "nome": wt["nome"], "caminho": str(wt["caminho"]),
                              "ramo": str(wt.get("branch", "")).removeprefix("refs/heads/") or None,
                              "commit": wt.get("HEAD"), "sujo": sujo})
        return {"areas": saida}

    @srv.tool()
    def area_derrubar(repo: str, nome: str, apagar_ramo: bool = False) -> dict[str, Any]:
        """Derruba uma área DEPOIS de salvar e verificar um backup (git bundle verify).

        Mudanças não commitadas viram um commit de backup antes. O ramo fica
        (a não ser que apagar_ramo=True). Restaurar: git fetch <bundle> HEAD:area/<nome>
        """
        r = _repo(repo)
        caminho = _area(repo, nome).resolve()
        if caminho not in [wt["caminho"] for wt in _areas_do_repo(repo)]:
            raise Erro(f"área inexistente: {caminho}")

        commit_backup = False
        if git(["status", "--porcelain"], caminho).stdout.strip():
            git(["add", "-A"], caminho)
            git([*IDENTIDADE, "commit", "--no-verify", "-m", "backup automático antes de derrubar a área"], caminho)
            commit_backup = True
        head = git(["rev-parse", "HEAD"], caminho).stdout.strip()

        carimbo = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        bundle = cfg.backups / repo / f"{nome}-{carimbo}.bundle"
        bundle.parent.mkdir(parents=True, exist_ok=True)
        git(["bundle", "create", str(bundle), "HEAD"], caminho)

        verificacao = git(["bundle", "verify", str(bundle)], r, checar=False)
        cabecas = git(["bundle", "list-heads", str(bundle)], r, checar=False).stdout.split()
        if verificacao.returncode != 0 or head not in cabecas:
            raise Erro(f"backup NÃO verificado; área mantida. Bundle em {bundle}")

        git(["worktree", "remove", "--force", str(caminho)], r)
        ramo_apagado = False
        if apagar_ramo:
            ramo_apagado = git(["branch", "-D", PREFIXO_RAMO + nome], r, checar=False).returncode == 0
        return {
            "derrubada": str(caminho),
            "backup": str(bundle),
            "backup_bytes": bundle.stat().st_size,
            "commit": head,
            "commit_de_backup_criado": commit_backup,
            "ramo_apagado": ramo_apagado,
            "como_restaurar": f"git -C {r} fetch {bundle} HEAD:{PREFIXO_RAMO}{nome}",
        }

    @srv.tool()
    def limpeza() -> dict[str, Any]:
        """MEDE o que dá pra apagar sem perder nada. Não apaga nada.

        Considera: áreas limpas já contidas no ramo principal, entradas de
        worktree órfãs, backups cujo commit já está no repo, lixo do git e a lixeira.
        """
        itens: list[dict] = []
        for nome_repo in sorted(cfg.repos):
            r = cfg.repos[nome_repo]
            principal = ramo_principal(r)
            for wt in _areas_do_repo(nome_repo):
                sujo = bool(git(["status", "--porcelain"], wt["caminho"]).stdout.strip())
                integrada = git(["merge-base", "--is-ancestor", "HEAD", principal], wt["caminho"],
                                checar=False).returncode == 0
                itens.append({
                    "tipo": "area", "repo": nome_repo, "nome": wt["nome"], "bytes": tamanho(wt["caminho"]),
                    "sem_perda": (not sujo) and integrada,
                    "motivo": "limpa e já no " + principal if (not sujo and integrada)
                    else ("tem mudanças não salvas" if sujo else f"tem commits fora do {principal}"),
                })
            orfas = git(["worktree", "prune", "--dry-run", "-v"], r, checar=False)
            for linha in (orfas.stdout + orfas.stderr).splitlines():
                if linha.strip():
                    itens.append({"tipo": "worktree_orfa", "repo": nome_repo, "detalhe": linha.strip(),
                                  "bytes": 0, "sem_perda": True, "motivo": "pasta já não existe"})
            objetos = dict(
                linha.split(": ", 1) for linha in git(["count-objects", "-v"], r).stdout.splitlines() if ": " in linha
            )
            lixo = int(objetos.get("size-garbage", 0)) * 1024
            soltos = int(objetos.get("size", 0)) * 1024
            if lixo or soltos:
                itens.append({"tipo": "git_gc", "repo": nome_repo, "bytes": lixo, "bytes_soltos": soltos,
                              "sem_perda": True, "motivo": "git gc compacta objetos soltos e remove lixo"})
            pasta_bk = cfg.backups / nome_repo
            for bundle in sorted(pasta_bk.glob("*.bundle")) if pasta_bk.is_dir() else []:
                cabecas = git(["bundle", "list-heads", str(bundle)], r, checar=False).stdout.split()
                shas = [c for c in cabecas if re.fullmatch(r"[0-9a-f]{40,64}", c)]
                contido = bool(shas) and all(
                    git(["branch", "--contains", s], r, checar=False).stdout.strip() for s in shas
                )
                itens.append({"tipo": "backup", "repo": nome_repo, "arquivo": str(bundle),
                              "bytes": bundle.stat().st_size, "sem_perda": contido,
                              "motivo": "commit já está num ramo do repo" if contido else "único lugar com esse commit"})
        if cfg.lixeira.is_dir():
            itens.append({"tipo": "lixeira", "caminho": str(cfg.lixeira), "bytes": tamanho(cfg.lixeira),
                          "sem_perda": False, "motivo": "arquivos apagados por apagar_arquivo (confira antes)"})
        return {
            "itens": itens,
            "recuperavel_sem_perda_bytes": sum(i["bytes"] for i in itens if i["sem_perda"]),
            "observacao": "nada foi apagado; isto é só a medição",
        }
