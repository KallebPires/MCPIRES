"""Tarefas para um modelo local (Ollama na sua GPU): disparar, acompanhar e cancelar.

Custo zero: roda na sua máquina. A tarefa corre em segundo plano no próprio
servidor; o estado fica em SQLite, então dá para consultar depois. Se o
servidor reiniciar no meio, a tarefa aparece como "interrompida".
"""

from __future__ import annotations

import asyncio
import sqlite3
import time
import uuid
from contextlib import contextmanager
from typing import Any

import httpx2
from mcp.server.mcpserver import MCPServer

from ..comum import Erro, Recursos

ESQUEMA = """
CREATE TABLE IF NOT EXISTS tarefas (
    id TEXT PRIMARY KEY, modelo TEXT NOT NULL, prompt TEXT NOT NULL, status TEXT NOT NULL,
    resposta TEXT, erro TEXT, criado REAL NOT NULL, inicio REAL, fim REAL, tokens INTEGER
)
"""
LIMITE_RESPOSTA = 20_000


def registrar(srv: MCPServer, rec: Recursos) -> None:
    cfg = rec.cfg
    fabrica = rec.http or httpx2.AsyncClient
    rodando: dict[str, asyncio.Task] = {}

    @contextmanager
    def _banco():
        cfg.ollama_banco.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(cfg.ollama_banco)
        con.row_factory = sqlite3.Row
        try:
            con.execute(ESQUEMA)
            yield con
            con.commit()
        finally:
            con.close()

    # tarefas que estavam rodando quando o servidor caiu não vão terminar
    with _banco() as con:
        con.execute("UPDATE tarefas SET status = 'interrompida', fim = ? WHERE status IN ('fila', 'rodando')",
                    (time.time(),))

    def _atualizar(id: str, **campos: Any) -> None:
        with _banco() as con:
            con.execute(f"UPDATE tarefas SET {', '.join(f'{k} = ?' for k in campos)} WHERE id = ?",
                        (*campos.values(), id))

    async def _rodar(id: str, corpo: dict) -> None:
        _atualizar(id, status="rodando", inicio=time.time())
        try:
            async with fabrica(base_url=cfg.ollama_url, timeout=cfg.ollama_tempo_s) as c:
                r = await c.post("/api/generate", json=corpo)
            if r.status_code >= 400:
                raise Erro(f"Ollama respondeu {r.status_code}: {r.text[:300]}")
            dados = r.json()
            _atualizar(id, status="concluida", resposta=dados.get("response", ""), fim=time.time(),
                       tokens=dados.get("eval_count"))
        except asyncio.CancelledError:
            _atualizar(id, status="cancelada", fim=time.time())
            raise
        except Exception as e:  # rede, timeout, Ollama fora do ar
            _atualizar(id, status="erro", erro=f"{type(e).__name__}: {e}"[:500], fim=time.time())
        finally:
            rodando.pop(id, None)

    def _resumo(l: sqlite3.Row, com_resposta: bool = False) -> dict:
        d = {"id": l["id"], "modelo": l["modelo"], "status": l["status"], "prompt": l["prompt"][:200],
             "erro": l["erro"], "tokens": l["tokens"],
             "duracao_s": round((l["fim"] or time.time()) - l["inicio"], 1) if l["inicio"] else None}
        if com_resposta:
            resposta = l["resposta"] or ""
            d["resposta"] = resposta[:LIMITE_RESPOSTA]
            d["resposta_cortada"] = len(resposta) > LIMITE_RESPOSTA
        return d

    @srv.tool()
    async def ollama_modelos() -> dict[str, Any]:
        """Modelos instalados no Ollama."""
        try:
            async with fabrica(base_url=cfg.ollama_url, timeout=15.0) as c:
                r = await c.get("/api/tags")
        except httpx2.HTTPError as e:
            raise Erro(f"Ollama fora do ar em {cfg.ollama_url}: {type(e).__name__}") from None
        return {"url": cfg.ollama_url, "modelos": [
            {"nome": m["name"], "tamanho": m.get("size"), "modificado": m.get("modified_at")}
            for m in r.json().get("models", [])]}

    @srv.tool()
    async def ollama_disparar(modelo: str, prompt: str, sistema: str | None = None,
                              opcoes: dict[str, Any] | None = None) -> dict[str, Any]:
        """Dispara uma tarefa no modelo local e volta na hora com o id. Acompanhe com ollama_status."""
        if len(rodando) >= cfg.ollama_max_simultaneas:
            raise Erro(f"já há {len(rodando)} tarefa(s) rodando (máximo {cfg.ollama_max_simultaneas})")
        id = uuid.uuid4().hex[:12]
        corpo: dict[str, Any] = {"model": modelo, "prompt": prompt, "stream": False}
        if sistema:
            corpo["system"] = sistema
        if opcoes:
            corpo["options"] = opcoes
        with _banco() as con:
            con.execute("INSERT INTO tarefas (id, modelo, prompt, status, criado) VALUES (?, ?, ?, 'fila', ?)",
                        (id, modelo, prompt, time.time()))
        rodando[id] = asyncio.get_running_loop().create_task(_rodar(id, corpo))
        return {"id": id, "status": "fila", "acompanhe": f"ollama_status(id='{id}')"}

    @srv.tool()
    def ollama_status(id: str) -> dict[str, Any]:
        """Status de uma tarefa (fila, rodando, concluida, erro, cancelada, interrompida) e a resposta."""
        with _banco() as con:
            l = con.execute("SELECT * FROM tarefas WHERE id = ?", (id,)).fetchone()
        if not l:
            raise Erro(f"tarefa {id} não existe")
        return _resumo(l, com_resposta=True)

    @srv.tool()
    def ollama_tarefas(limite: int = 20) -> dict[str, Any]:
        """Últimas tarefas disparadas."""
        with _banco() as con:
            linhas = con.execute("SELECT * FROM tarefas ORDER BY criado DESC LIMIT ?", (limite,)).fetchall()
        return {"tarefas": [_resumo(l) for l in linhas]}

    @srv.tool()
    async def ollama_cancelar(id: str) -> dict[str, Any]:
        """Cancela uma tarefa que ainda está rodando."""
        tarefa = rodando.get(id)
        if not tarefa:
            raise Erro(f"tarefa {id} não está rodando")
        tarefa.cancel()
        try:
            await tarefa
        except asyncio.CancelledError:
            pass
        return {"id": id, "status": "cancelada"}
