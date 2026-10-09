"""Portão HTTP: fica na frente do app streamable HTTP do SDK.

Ordem das checagens em toda requisição:
  1. arquivo de trava existe  -> 503 para tudo (inclusive /healthz e quem tem token)
  2. /healthz                 -> 200 público
  3. token                    -> cabeçalho "Authorization: Bearer <t>" ou URL /mcp/<t>/
  4. reescreve o caminho para /mcp (o token sai do scope) e passa adiante

O token nunca vai para resposta, log ou erro: o caminho reescrito apaga o
token de `path` e `raw_path`, e o cabeçalho Authorization é removido antes de
chegar ao SDK. O nome do token fica em scope["mcpires.token"].
"""

from __future__ import annotations

import json
from typing import Any, Awaitable, Callable

from .acesso import Tokens

CHAVE_TOKEN = "mcpires.token"
CAMINHO_MCP = "/mcp"

ASGIApp = Callable[[dict, Callable, Callable], Awaitable[None]]


async def _json(send: Callable, status: int, corpo: dict[str, Any]) -> None:
    dados = json.dumps(corpo, ensure_ascii=False).encode()
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [(b"content-type", b"application/json; charset=utf-8"),
                    (b"content-length", str(len(dados)).encode()),
                    (b"cache-control", b"no-store")],
    })
    await send({"type": "http.response.body", "body": dados})


def separar_caminho(caminho: str) -> tuple[bool, str | None]:
    """('/mcp/abc/') -> (True, 'abc'); ('/mcp') -> (True, None); outro -> (False, None)."""
    if caminho in (CAMINHO_MCP, CAMINHO_MCP + "/"):
        return True, None
    if not caminho.startswith(CAMINHO_MCP + "/"):
        return False, None
    resto = caminho[len(CAMINHO_MCP) + 1:].rstrip("/")
    if not resto or "/" in resto:
        return False, None
    return True, resto


def token_do_cabecalho(headers: list[tuple[bytes, bytes]]) -> str | None:
    for nome, valor in headers:
        if nome.lower() == b"authorization":
            texto = valor.decode("latin-1").strip()
            if texto[:7].lower() == "bearer ":
                return texto[7:].strip() or None
    return None


class Portao:
    def __init__(self, app: ASGIApp, tokens: Tokens, trava, versao: str = ""):
        self.app = app
        self.tokens = tokens
        self.trava = trava  # Path do arquivo de trava
        self.versao = versao

    async def __call__(self, scope: dict, receive: Callable, send: Callable) -> None:
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if scope["type"] != "http":
            return  # websocket etc.: não atendemos

        if self.trava.exists():
            return await _json(send, 503, {"status": "desligado"})

        caminho = scope.get("path", "")
        if caminho == "/healthz":
            return await _json(send, 200, {"status": "ok", "versao": self.versao})

        eh_mcp, token_url = separar_caminho(caminho)
        if not eh_mcp:
            # 404 antes do token: descoberta OAuth (/.well-known/...) não pode
            # receber 401, senão o claude.ai tenta um fluxo OAuth que não existe.
            return await _json(send, 404, {"erro": "não encontrado"})
        token_cab = token_do_cabecalho(scope.get("headers", []))
        nome = self.tokens.conferir(token_cab) if token_cab else self.tokens.conferir(token_url)
        if not nome:
            return await _json(send, 401, {"erro": "não autorizado"})

        novo = dict(scope)
        novo["path"] = CAMINHO_MCP
        novo["raw_path"] = CAMINHO_MCP.encode()
        novo["headers"] = [(k, v) for k, v in scope.get("headers", []) if k.lower() != b"authorization"]
        novo[CHAVE_TOKEN] = nome
        return await self.app(novo, receive, send)
