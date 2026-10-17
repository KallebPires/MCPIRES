"""Painel da factory (SPEC §7.5) medido no próprio GitHub, sem banco.

O número que importa para a escala é o custo marginal por site: tempo do
pedido ao PR, minutos de máquina e minutos humanos. Tudo sai do que o GitHub
já registra: issues, comentários do robô, PRs mergeados, execuções do Actions
e comentários "/tempo 25m motivo" que o humano deixa ao intervir.
"""

from __future__ import annotations

import re
import statistics
from datetime import datetime, timedelta, timezone
from typing import Any

from mcp.server.mcpserver import MCPServer

from ..comum import Recursos
from ..github_api import GitHub

TEMPO_RE = re.compile(r"^/tempo\s+(\d+(?:[.,]\d+)?)\s*(h|hora|horas|m|min|minutos?)\b", re.IGNORECASE | re.MULTILINE)
PRONTO_RE = re.compile(r"^(Pronto|Site gerado): ")
LIMITE_ACTIONS_GRATIS = 2000  # minutos/mês em repositório privado no plano Free


def _data(iso: str | None) -> datetime | None:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")) if iso else None


def minutos_de_tempo(texto: str) -> float:
    """Soma os "/tempo 25m" e "/tempo 1,5h" de um comentário, em minutos."""
    total = 0.0
    for valor, unidade in TEMPO_RE.findall(texto or ""):
        n = float(valor.replace(",", "."))
        total += n * 60 if unidade.lower().startswith("h") else n
    return total


def minutos_da_execucao(run: dict[str, Any]) -> float:
    """Duração de uma execução do Actions (início -> última atualização), em minutos."""
    ini, fim = _data(run.get("run_started_at")), _data(run.get("updated_at"))
    if run.get("status") != "completed" or not ini or not fim:
        return 0.0
    return max(0.0, (fim - ini).total_seconds() / 60)


def tipo_do_pr(ramo: str) -> str:
    for prefixo, tipo in (("site/", "site"), ("ajuste/", "ajuste"), ("claude/", "agente")):
        if ramo.startswith(prefixo):
            return tipo
    return "outro"


def mediana(valores: list[float]) -> float | None:
    return round(statistics.median(valores), 1) if valores else None


def registrar(srv: MCPServer, rec: Recursos) -> None:
    gh = GitHub(rec)

    @srv.tool()
    async def factory_metricas(dias: int = 30, repo: str | None = None) -> dict[str, Any]:
        """Painel da factory nos últimos `dias`: pedidos de site e horas até o PR, sites e
        ajustes entregues, minutos de Actions por workflow (teto grátis 2.000/mês) e minutos
        humanos registrados com "/tempo 25m motivo". Só leitura."""
        r = gh.repo(repo)
        agora = datetime.now(timezone.utc)
        desde = agora - timedelta(days=max(1, min(dias, 365)))
        desde_iso = desde.strftime("%Y-%m-%dT%H:%M:%SZ")

        pedidos = await gh.pedir("GET", f"/repos/{r}/issues",
                                 params={"labels": "pedido-site", "state": "all", "since": desde_iso, "per_page": 100})
        pedidos = [p for p in pedidos if "pull_request" not in p and _data(p["created_at"]) >= desde]
        horas_ate_pr = []
        for p in pedidos[:30]:  # teto de chamadas: 1 por pedido
            comentarios = await gh.pedir("GET", f"/repos/{r}/issues/{p['number']}/comments", params={"per_page": 100})
            pronto = next((c for c in comentarios if PRONTO_RE.match(c.get("body") or "")), None)
            if pronto:
                horas_ate_pr.append((_data(pronto["created_at"]) - _data(p["created_at"])).total_seconds() / 3600)

        prs = await gh.pedir("GET", f"/repos/{r}/pulls",
                             params={"state": "closed", "per_page": 100, "sort": "updated", "direction": "desc"})
        entregues: dict[str, int] = {}
        for p in prs:
            if p.get("merged_at") and _data(p["merged_at"]) >= desde:
                t = tipo_do_pr(p["head"]["ref"])
                entregues[t] = entregues.get(t, 0) + 1

        runs = await gh.pedir("GET", f"/repos/{r}/actions/runs",
                              params={"created": f">={desde.strftime('%Y-%m-%d')}", "per_page": 100})
        por_workflow: dict[str, float] = {}
        for run in runs.get("workflow_runs", []):
            nome = run.get("name") or "?"
            por_workflow[nome] = por_workflow.get(nome, 0.0) + minutos_da_execucao(run)
        total_actions = sum(por_workflow.values())

        comentarios = await gh.pedir("GET", f"/repos/{r}/issues/comments",
                                     params={"since": desde_iso, "per_page": 100})
        minutos_humanos = sum(minutos_de_tempo(c.get("body") or "") for c in comentarios)

        sites = entregues.get("site", 0)
        return {
            "repo": r, "dias": dias,
            "pedidos_de_site": len(pedidos),
            "horas_do_pedido_ao_pr": {"mediana": mediana(horas_ate_pr), "medidos": len(horas_ate_pr)},
            "entregues": entregues,
            "minutos_actions": {"total": round(total_actions), "por_workflow": {k: round(v) for k, v in
                                                                                  sorted(por_workflow.items())},
                                "projecao_30_dias": round(total_actions * 30 / max(1, dias)),
                                "teto_gratis_mes": LIMITE_ACTIONS_GRATIS,
                                "obs": "duração do início à última atualização; até 100 execuções"},
            "minutos_humanos": round(minutos_humanos),
            "minutos_humanos_por_site": round(minutos_humanos / sites) if sites else None,
            "como_registrar_tempo": "comente '/tempo 25m motivo' na issue ou PR em que trabalhou",
        }
