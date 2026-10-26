"""Monta o MCPServer, a auditoria e o app HTTP completo."""

from __future__ import annotations

import time
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from . import __version__
from .acesso import Tokens
from .auditoria import Auditoria
from .cofre import abrir as abrir_cofre
from .comum import Recursos
from .config import Config
from .ferramentas import (areas, cloudflare, eventos, github, loja, maquina, memoria, meta, navegador,
                          ociosidade, ollama, quadro, searchconsole, telefonia, terraform)
from .portao import CHAVE_TOKEN, Portao

INSTRUCOES = (
    "Servidor MCP pessoal. Ferramentas que mudam algo fora da máquina só agem com "
    "confirmar=True; sem isso devolvem o que fariam. Segredos: só nomes (ferramenta "
    "segredos); use-os em executar(segredos=[...]) como variáveis de ambiente."
)


def _campo(resultado: Any, nome: str, alias: str) -> Any:
    if isinstance(resultado, dict):
        return resultado.get(alias, resultado.get(nome))
    return getattr(resultado, nome, None)


def _texto_erro(resultado: Any) -> str | None:
    for item in _campo(resultado, "content", "content") or []:
        texto = item.get("text") if isinstance(item, dict) else getattr(item, "text", None)
        if texto:
            return texto
    return None


def middleware_auditoria(auditoria: Auditoria):
    async def auditar(ctx, call_next):
        if ctx.method != "tools/call":
            return await call_next(ctx)
        params = ctx.params or {}
        request = ctx.request
        token = request.scope.get(CHAVE_TOKEN) if request is not None and hasattr(request, "scope") else None
        inicio = time.perf_counter()
        try:
            resultado = await call_next(ctx)
        except Exception as e:
            auditoria.registrar(ferramenta=str(params.get("name")), token=token,
                                duracao_ms=(time.perf_counter() - inicio) * 1000, ok=False,
                                argumentos=params.get("arguments"), erro=f"{type(e).__name__}: {e}")
            raise
        falhou = bool(_campo(resultado, "is_error", "isError"))
        auditoria.registrar(ferramenta=str(params.get("name")), token=token,
                            duracao_ms=(time.perf_counter() - inicio) * 1000, ok=not falhou,
                            argumentos=params.get("arguments"),
                            erro=_texto_erro(resultado) if falhou else None)
        return resultado

    return auditar


def criar_mcp(rec: Recursos, auditoria: Auditoria) -> MCPServer:
    srv = MCPServer(
        "mcpires",
        version=__version__,
        instructions=INSTRUCOES,
        middleware=[middleware_auditoria(auditoria)],
    )
    for modulo in (maquina, ociosidade, areas, memoria, github, cloudflare, terraform, searchconsole, meta,
                   navegador, telefonia, loja, eventos, quadro, ollama):
        modulo.registrar(srv, rec)
    return srv


def criar_app(cfg: Config, rec: Recursos | None = None):
    """App ASGI final: Portao (trava, healthz, token) -> app streamable HTTP do SDK."""
    rec = rec or Recursos(cfg=cfg, cofre=abrir_cofre(cfg))
    auditoria = Auditoria(cfg.auditoria, mascarar=rec.cofre.mascarar)
    srv = criar_mcp(rec, auditoria)
    seguranca = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=cfg.hosts_permitidos,
        allowed_origins=[f"https://{cfg.dominio}"] if cfg.dominio else [],
    )
    interno = srv.streamable_http_app(
        streamable_http_path="/mcp",
        transport_security=seguranca,
        host=cfg.host,
    )
    return Portao(interno, Tokens(cfg.tokens), cfg.trava, versao=__version__)
