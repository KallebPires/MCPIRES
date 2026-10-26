"""Navegador headless (Playwright/Chromium): abrir, extrair texto, screenshot e sessão logada.

Sessões: o login por formulário usa usuário e senha do cofre (por nome) e
guarda os cookies em ~/.mcpires/navegador/<sessao>.json (0600, bloqueado para
as ferramentas de arquivo). Inversa do login: navegador_sair.
Só http(s): file://, chrome:// etc. são recusados (senão daria pra ler o cofre).
"""

from __future__ import annotations

import json
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from mcp.server.mcpserver import Image, MCPServer

from ..cofre import ErroCofre
from ..comum import Erro, Recursos

NOME_SESSAO = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
LIMITE_TEXTO = 40_000


def registrar(srv: MCPServer, rec: Recursos) -> None:
    cfg = rec.cfg

    def _url(url: str) -> str:
        if urlparse(url).scheme not in ("http", "https"):
            raise Erro("só endereços http:// ou https://")
        return url

    def _arquivo_sessao(sessao: str) -> Path:
        if not NOME_SESSAO.match(sessao):
            raise Erro("nome de sessão: minúsculas, dígitos, _ e -")
        return cfg.navegador_sessoes / f"{sessao}.json"

    @asynccontextmanager
    async def _pagina(sessao: str | None = None, largura: int = 1280, altura: int = 800):
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            raise Erro("Playwright não instalado: pip install 'mcpires[navegador]' && playwright install chromium") from None
        estado = None
        if sessao:
            estado = _arquivo_sessao(sessao)
            if not estado.exists():
                raise Erro(f"sessão '{sessao}' não existe; faça navegador_login antes")
        async with async_playwright() as p:
            navegador = await p.chromium.launch(executable_path=cfg.navegador_executavel or None)
            try:
                contexto = await navegador.new_context(
                    storage_state=str(estado) if estado else None,
                    viewport={"width": largura, "height": altura}, locale="pt-BR")
                yield contexto, await contexto.new_page()
            finally:
                await navegador.close()

    async def _ir(pagina: Any, url: str, esperar: str, tempo: int) -> Any:
        try:
            return await pagina.goto(_url(url), wait_until=esperar, timeout=tempo * 1000)
        except Erro:
            raise
        except Exception as e:  # erros do Playwright viram mensagem curta
            raise Erro(f"não abriu {url}: {str(e).splitlines()[0][:200]}") from None

    @srv.tool()
    async def navegador_abrir(url: str, sessao: str | None = None,
                              esperar: Literal["load", "domcontentloaded", "networkidle"] = "load",
                              tempo: int = 30, seletor: str | None = None) -> dict[str, Any]:
        """Abre uma página e extrai o texto visível (ou só o de `seletor`). `sessao` usa um login salvo."""
        async with _pagina(sessao) as (_ctx, pagina):
            resposta = await _ir(pagina, url, esperar, tempo)
            alvo = pagina.locator(seletor).first if seletor else pagina.locator("body")
            texto = await alvo.inner_text(timeout=tempo * 1000)
            return {
                "url_final": pagina.url, "status": resposta.status if resposta else None,
                "titulo": await pagina.title(),
                "texto": rec.cofre.mascarar(texto[:LIMITE_TEXTO]), "cortado": len(texto) > LIMITE_TEXTO,
            }

    @srv.tool()
    async def navegador_screenshot(url: str, pagina_inteira: bool = True, sessao: str | None = None,
                                   largura: int = 1280, altura: int = 800, tempo: int = 30) -> Image:
        """Screenshot PNG da página (inteira por padrão). Também fica salvo em ~/.mcpires/capturas."""
        async with _pagina(sessao, largura, altura) as (_ctx, pagina):
            await _ir(pagina, url, "load", tempo)
            dados = await pagina.screenshot(full_page=pagina_inteira, type="png")
        cfg.capturas.mkdir(parents=True, exist_ok=True)
        nome = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f") + ".png"
        (cfg.capturas / nome).write_bytes(dados)
        return Image(data=dados, format="png")

    @srv.tool()
    async def navegador_login(sessao: str, url: str, usuario_segredo: str, senha_segredo: str,
                              seletor_usuario: str, seletor_senha: str, seletor_enviar: str,
                              sucesso_seletor: str | None = None, sucesso_url_contem: str | None = None,
                              tempo: int = 30) -> dict[str, Any]:
        """Faz login por formulário com usuário/senha do cofre (pelos NOMES) e salva a sessão.

        Depois use `sessao=<nome>` em navegador_abrir/screenshot. Para confirmar que
        entrou, informe sucesso_seletor (algo que só aparece logado) ou sucesso_url_contem.
        Inversa: navegador_sair.
        """
        arquivo = _arquivo_sessao(sessao)
        try:
            usuario = rec.cofre.obter(usuario_segredo)
            senha = rec.cofre.obter(senha_segredo)
        except ErroCofre as e:
            raise Erro(str(e)) from None
        async with _pagina() as (contexto, pagina):
            await _ir(pagina, url, "load", tempo)
            try:
                await pagina.fill(seletor_usuario, usuario, timeout=tempo * 1000)
                await pagina.fill(seletor_senha, senha, timeout=tempo * 1000)
                await pagina.click(seletor_enviar, timeout=tempo * 1000)
                await pagina.wait_for_load_state("load", timeout=tempo * 1000)
                if sucesso_seletor:
                    await pagina.wait_for_selector(sucesso_seletor, timeout=tempo * 1000)
            except Exception as e:
                raise Erro(f"login não completou: {rec.cofre.mascarar(str(e).splitlines()[0][:200])}") from None
            if sucesso_url_contem and sucesso_url_contem not in pagina.url:
                raise Erro(f"login parece ter falhado: a URL final não contém {sucesso_url_contem!r}")
            arquivo.parent.mkdir(parents=True, exist_ok=True)
            os.chmod(arquivo.parent, 0o700)
            estado = await contexto.storage_state()
            fd = os.open(arquivo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(estado, f)
            return {"sessao": sessao, "url_final": pagina.url, "cookies": len(estado.get("cookies", []))}

    @srv.tool()
    def navegador_sessoes() -> dict[str, Any]:
        """Lista as sessões logadas salvas (só os nomes)."""
        pasta = cfg.navegador_sessoes
        return {"sessoes": sorted(p.stem for p in pasta.glob("*.json")) if pasta.is_dir() else []}

    @srv.tool()
    def navegador_sair(sessao: str) -> dict[str, Any]:
        """Apaga uma sessão logada salva (inversa de navegador_login)."""
        arquivo = _arquivo_sessao(sessao)
        if not arquivo.exists():
            raise Erro(f"sessão inexistente: {sessao}")
        arquivo.unlink()
        return {"sessao": sessao, "apagada": True}
