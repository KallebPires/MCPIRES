"""Quadro de tarefas local (SQLite): criar, mover, listar, editar e apagar."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any

from mcp.server.mcpserver import MCPServer

from ..comum import Erro, Recursos

ESQUEMA = """
CREATE TABLE IF NOT EXISTS tarefas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    titulo TEXT NOT NULL,
    descricao TEXT NOT NULL DEFAULT '',
    coluna TEXT NOT NULL,
    prioridade INTEGER NOT NULL DEFAULT 0,
    criado TEXT NOT NULL,
    atualizado TEXT NOT NULL,
    historico TEXT NOT NULL DEFAULT '[]'
)
"""


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def registrar(srv: MCPServer, rec: Recursos) -> None:
    cfg = rec.cfg

    @contextmanager
    def _banco():
        cfg.quadro.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(cfg.quadro)
        con.row_factory = sqlite3.Row
        try:
            con.execute(ESQUEMA)
            yield con
            con.commit()
        finally:
            con.close()

    def _coluna(coluna: str) -> str:
        if coluna not in cfg.quadro_colunas:
            raise Erro(f"coluna inválida: {coluna}. Colunas: {', '.join(cfg.quadro_colunas)}")
        return coluna

    def _tarefa(linha: sqlite3.Row) -> dict:
        d = dict(linha)
        d["historico"] = json.loads(d["historico"])
        return d

    def _obter(con, id: int) -> sqlite3.Row:
        linha = con.execute("SELECT * FROM tarefas WHERE id = ?", (id,)).fetchone()
        if not linha:
            raise Erro(f"tarefa {id} não existe")
        return linha

    @srv.tool()
    def quadro_criar(titulo: str, descricao: str = "", coluna: str | None = None, prioridade: int = 0) -> dict[str, Any]:
        """Cria uma tarefa (coluna padrão: a primeira). Inversa: quadro_apagar."""
        if not titulo.strip():
            raise Erro("título vazio")
        col = _coluna(coluna or cfg.quadro_colunas[0])
        agora = _agora()
        with _banco() as con:
            cur = con.execute(
                "INSERT INTO tarefas (titulo, descricao, coluna, prioridade, criado, atualizado, historico) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (titulo.strip(), descricao, col, prioridade, agora, agora,
                 json.dumps([{"data": agora, "coluna": col}])))
            return _tarefa(_obter(con, cur.lastrowid))

    @srv.tool()
    def quadro_mover(id: int, coluna: str) -> dict[str, Any]:
        """Move uma tarefa de coluna (fica registrado no histórico)."""
        col = _coluna(coluna)
        with _banco() as con:
            t = _obter(con, id)
            historico = json.loads(t["historico"]) + [{"data": _agora(), "coluna": col, "de": t["coluna"]}]
            con.execute("UPDATE tarefas SET coluna = ?, atualizado = ?, historico = ? WHERE id = ?",
                        (col, _agora(), json.dumps(historico), id))
            return _tarefa(_obter(con, id))

    @srv.tool()
    def quadro_editar(id: int, titulo: str | None = None, descricao: str | None = None,
                      prioridade: int | None = None) -> dict[str, Any]:
        """Edita título, descrição ou prioridade de uma tarefa."""
        with _banco() as con:
            t = _obter(con, id)
            con.execute("UPDATE tarefas SET titulo = ?, descricao = ?, prioridade = ?, atualizado = ? WHERE id = ?",
                        (titulo if titulo is not None else t["titulo"],
                         descricao if descricao is not None else t["descricao"],
                         prioridade if prioridade is not None else t["prioridade"], _agora(), id))
            return _tarefa(_obter(con, id))

    @srv.tool()
    def quadro_listar(coluna: str | None = None, busca: str | None = None) -> dict[str, Any]:
        """Lista tarefas agrupadas por coluna (maior prioridade primeiro)."""
        sql, args = "SELECT * FROM tarefas WHERE 1=1", []
        if coluna:
            sql += " AND coluna = ?"
            args.append(_coluna(coluna))
        if busca:
            sql += " AND (titulo LIKE ? OR descricao LIKE ?)"
            args += [f"%{busca}%"] * 2
        with _banco() as con:
            linhas = [_tarefa(l) for l in con.execute(sql + " ORDER BY prioridade DESC, id", args)]
        colunas = [coluna] if coluna else cfg.quadro_colunas
        return {"colunas": {c: [t for t in linhas if t["coluna"] == c] for c in colunas}, "total": len(linhas)}

    @srv.tool()
    def quadro_apagar(id: int) -> dict[str, Any]:
        """Apaga uma tarefa (devolve o que foi apagado, para recriar se preciso)."""
        with _banco() as con:
            t = _tarefa(_obter(con, id))
            con.execute("DELETE FROM tarefas WHERE id = ?", (id,))
            return {"apagada": t}
