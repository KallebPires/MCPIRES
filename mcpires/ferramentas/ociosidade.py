"""Ociosidade: mede a máquina contra a regra de recolhimento da Oracle Always Free."""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from typing import Any

from mcp.server.mcpserver import MCPServer

from ..comum import Recursos

JANELA = timedelta(days=7)


def p95(valores: list[float]) -> float:
    if not valores:
        return 0.0
    ordenados = sorted(valores)
    return ordenados[max(0, math.ceil(0.95 * len(ordenados)) - 1)]


def avaliar(amostras: list[dict], agora: datetime, limite_pct: float, amostra_s: float) -> dict[str, Any]:
    recentes = [a for a in amostras if agora - datetime.fromisoformat(a["data"]) <= JANELA]
    if not recentes:
        return {"status": "sem_dados", "alerta": "nenhuma amostra nos últimos 7 dias: o lastro está rodando?"}
    ultima = max(datetime.fromisoformat(a["data"]) for a in recentes)
    atraso = (agora - ultima).total_seconds()
    cpu = p95([a["cpu_pct"] for a in recentes])
    mem = p95([a["mem_pct"] for a in recentes])
    mem_min = min(a["mem_pct"] for a in recentes)
    primeira = min(datetime.fromisoformat(a["data"]) for a in recentes)
    resumo = {
        "limite_pct": limite_pct,
        "cpu_p95_pct": cpu,
        "mem_p95_pct": mem,
        "mem_minima_pct": mem_min,
        "rede_p95_bps": p95([a.get("rede_bps", 0) for a in recentes]),
        "lastro_atual_bytes": max(recentes, key=lambda a: a["data"]).get("lastro_bytes", 0),
        "amostras": len(recentes),
        "horas_cobertas": round((agora - primeira).total_seconds() / 3600, 1),
        "ultima_amostra_ha_s": round(atraso),
    }
    if atraso > 3 * amostra_s:
        return {"status": "parado", "alerta": "o lastro parou de amostrar; confira: systemctl status mcpires-lastro",
                **resumo}
    if cpu < limite_pct and mem < limite_pct:
        return {"status": "risco", "alerta": "CPU e memória abaixo da linha: a Oracle pode recolher a máquina",
                **resumo}
    return {"status": "ok", "margem_mem_pct": round(mem - limite_pct, 1), **resumo}


def registrar(srv: MCPServer, rec: Recursos) -> None:
    cfg = rec.cfg

    @srv.tool()
    def ociosidade() -> dict[str, Any]:
        """Mostra se a máquina está acima da linha de ociosidade da Oracle Always Free.

        Lê as amostras gravadas pelo lastro (serviço mcpires-lastro) e devolve o
        p95 de CPU e memória dos últimos 7 dias contra o limite (20%).
        status: ok | risco | parado | sem_dados.
        """
        amostras = []
        if cfg.amostras.exists():
            for linha in cfg.amostras.read_text(encoding="utf-8").splitlines():
                try:
                    amostras.append(json.loads(linha))
                except ValueError:
                    continue
        return avaliar(amostras, datetime.now(timezone.utc), cfg.lastro_limite_pct, cfg.lastro_amostra_s)
