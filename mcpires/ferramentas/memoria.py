"""Memória: busca nos arquivos de sessão do Claude Code (~/.claude/projects/*/*.jsonl)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from ..comum import Erro, Recursos

JANELA = 160
MAX_TEXTO_SESSAO = 2000


def data(texto: str | None, fim_do_dia: bool = False) -> datetime | None:
    """Aceita 'AAAA-MM-DD' ou ISO 8601; sem fuso = UTC."""
    if not texto:
        return None
    try:
        d = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except ValueError:
        raise Erro(f"data inválida: {texto!r} (use AAAA-MM-DD)") from None
    if len(texto) == 10 and fim_do_dia:
        d = d.replace(hour=23, minute=59, second=59, microsecond=999999)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def texto_da_mensagem(obj: dict[str, Any]) -> str:
    msg = obj.get("message")
    if isinstance(msg, dict):
        conteudo = msg.get("content")
    else:
        conteudo = obj.get("content") or obj.get("summary")
    if isinstance(conteudo, str):
        return conteudo
    partes = []
    for bloco in conteudo or []:
        if not isinstance(bloco, dict):
            continue
        if bloco.get("type") == "text":
            partes.append(bloco.get("text", ""))
        elif bloco.get("type") == "tool_use":
            partes.append(f"[ferramenta {bloco.get('name')}] {json.dumps(bloco.get('input'), ensure_ascii=False)}")
        elif bloco.get("type") == "tool_result":
            c = bloco.get("content")
            partes.append(c if isinstance(c, str) else json.dumps(c, ensure_ascii=False))
    return "\n".join(p for p in partes if p)


def papel(obj: dict[str, Any]) -> str:
    msg = obj.get("message")
    if isinstance(msg, dict) and msg.get("role"):
        return msg["role"]
    return str(obj.get("type", "?"))


def instante(obj: dict[str, Any]) -> datetime | None:
    ts = obj.get("timestamp")
    if not isinstance(ts, str):
        return None
    try:
        d = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def registrar(srv: MCPServer, rec: Recursos) -> None:
    cfg = rec.cfg

    def _arquivos(projeto: str | None) -> list[Path]:
        raiz = cfg.memoria_pasta
        if not raiz.is_dir():
            return []
        arquivos = [p for p in raiz.glob("*/*.jsonl") if not projeto or projeto.lower() in p.parent.name.lower()]
        return sorted(arquivos, key=lambda p: p.stat().st_mtime, reverse=True)

    @srv.tool()
    def memoria_buscar(texto: str, desde: str | None = None, ate: str | None = None,
                       projeto: str | None = None, limite: int = 20) -> dict[str, Any]:
        """Busca texto (sem diferenciar maiúsculas) nas sessões antigas do Claude Code.

        desde/ate: AAAA-MM-DD ou ISO 8601. projeto: pedaço do nome da pasta do projeto.
        Devolve trechos com sessão, data e papel; mais recentes primeiro.
        """
        if not texto.strip():
            raise Erro("texto vazio")
        d0, d1 = data(desde), data(ate, fim_do_dia=True)
        agulha = texto.lower()
        mascarar = rec.cofre.mascarador()
        achados: list[dict] = []
        arquivos_lidos = 0
        for arquivo in _arquivos(projeto):
            if d0 and datetime.fromtimestamp(arquivo.stat().st_mtime, timezone.utc) < d0:
                continue  # nada nesse arquivo é mais novo que `desde`
            arquivos_lidos += 1
            with open(arquivo, encoding="utf-8", errors="replace") as f:
                for numero, linha in enumerate(f, start=1):
                    if agulha not in linha.lower():
                        continue
                    try:
                        obj = json.loads(linha)
                    except ValueError:
                        continue
                    quando = instante(obj)
                    if (d0 and (not quando or quando < d0)) or (d1 and (not quando or quando > d1)):
                        continue
                    # mascara o corpo inteiro ANTES de recortar: recortar antes deixava
                    # o pedaço de um segredo partido na borda da janela sem ***
                    corpo = mascarar(texto_da_mensagem(obj))
                    pos = corpo.lower().find(agulha)
                    if pos < 0:
                        continue
                    trecho = corpo[max(0, pos - JANELA): pos + len(texto) + JANELA]
                    achados.append({
                        "sessao": obj.get("sessionId") or arquivo.stem,
                        "projeto": arquivo.parent.name,
                        "data": quando.isoformat() if quando else None,
                        "papel": papel(obj),
                        "trecho": trecho,
                        "linha": numero,
                    })
        achados.sort(key=lambda a: a["data"] or "", reverse=True)
        return {"resultados": achados[:limite], "total": len(achados), "arquivos_lidos": arquivos_lidos}

    @srv.tool()
    def memoria_sessao(sessao: str, inicio: int = 1, quantidade: int = 50) -> dict[str, Any]:
        """Lê as mensagens de uma sessão antiga (id da sessão), a partir da mensagem `inicio`."""
        if "/" in sessao or ".." in sessao:
            raise Erro("id de sessão inválido")
        candidatos = list(cfg.memoria_pasta.glob(f"*/{sessao}.jsonl")) if cfg.memoria_pasta.is_dir() else []
        if not candidatos:
            raise Erro(f"sessão não encontrada: {sessao}")
        mensagens = []
        mascarar = rec.cofre.mascarador()
        with open(candidatos[0], encoding="utf-8", errors="replace") as f:
            for linha in f:
                try:
                    obj = json.loads(linha)
                except ValueError:
                    continue
                corpo = texto_da_mensagem(obj)
                if not corpo or papel(obj) not in ("user", "assistant"):
                    continue
                quando = instante(obj)
                mensagens.append({"data": quando.isoformat() if quando else None, "papel": papel(obj),
                                  "texto": mascarar(corpo)[:MAX_TEXTO_SESSAO]})
        fatia = mensagens[max(0, inicio - 1): inicio - 1 + quantidade]
        return {"sessao": sessao, "projeto": candidatos[0].parent.name, "mensagens": fatia,
                "total_mensagens": len(mensagens)}
