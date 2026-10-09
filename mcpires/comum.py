"""Peças comuns às ferramentas."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from mcp.server.mcpserver.exceptions import ToolError

from .cofre import Cofre
from .config import Config


class Erro(ToolError):
    """Falha prevista: a mensagem vai para o modelo (nunca ponha segredo nela)."""


@dataclass
class Recursos:
    """O que as ferramentas recebem: config, cofre e fábricas trocáveis em teste."""

    cfg: Config
    cofre: Cofre
    # fábrica de cliente HTTP (httpx2.AsyncClient); nos testes vira MockTransport
    http: Callable[..., Any] | None = None
    extras: dict[str, Any] = field(default_factory=dict)


def plano(acao: str, **detalhes: Any) -> dict[str, Any]:
    """Resposta padrão de quem muda algo fora da máquina e não recebeu confirmar=True."""
    return {
        "executado": False,
        "faria": acao,
        "detalhes": detalhes,
        "como_executar": "chame de novo com confirmar=True",
    }


def dentro_de(caminho: Path, bloqueados: list[Path]) -> bool:
    alvo = caminho.resolve()
    return any(alvo == b or b in alvo.parents for b in bloqueados)
