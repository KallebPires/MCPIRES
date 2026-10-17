"""navegar: captura de tela de uma URL, devolvida como imagem ao modelo.

Regra da casa (Thiago): quem vai propor ou mudar uma tela tira a foto antes,
porque deduzir a interface é chute. Usa o navegador da fábrica (CLI "foto"),
que já resolve Chromium atrás de proxy.
"""

from __future__ import annotations

import asyncio
import json
import time
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.utilities.types import Image
from mcp_types import TextContent

from ..comum import Erro, Recursos

TEMPO = 120


def registrar(srv: MCPServer, rec: Recursos) -> None:
    cfg = rec.cfg

    @srv.tool()
    async def navegar(url: str, largura: int = 390, altura: int = 844,
                      pagina_inteira: bool = False) -> list[TextContent | Image]:
        """Abre uma URL num Chromium e devolve a captura de tela (PNG) com status HTTP e título.
        largura 390 = celular, 1280 = desktop. Use antes de propor mudança numa tela."""
        if not url.startswith(("http://", "https://")):
            raise Erro("url deve começar com http:// ou https://")
        if not cfg.fabrica_pasta:
            raise Erro("configure fabrica.pasta: o navegador usado é o da fábrica (npm ci e Chromium instalados lá)")
        pasta = cfg.home / "capturas"
        pasta.mkdir(parents=True, exist_ok=True)
        arquivo = pasta / f"{int(time.time() * 1000)}.png"
        args = ["node", "bin/fabrica.mjs", "foto", url, "--saida", str(arquivo), "--largura", str(largura),
                "--altura", str(altura), "--json"] + (["--pagina-inteira"] if pagina_inteira else [])
        proc = await asyncio.create_subprocess_exec(*args, cwd=str(cfg.fabrica_pasta),
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            saida, erro = await asyncio.wait_for(proc.communicate(), TEMPO)
        except asyncio.TimeoutError:
            proc.kill()
            raise Erro(f"navegar passou de {TEMPO} s") from None
        try:
            dados = json.loads(saida.decode(errors="replace") or "{}")
        except ValueError:
            dados = {}
        if proc.returncode != 0 or not arquivo.exists():
            raise Erro(f"não consegui capturar {url}: {dados.get('mensagem') or erro.decode(errors='replace')[-300:]}")
        resumo = {"url": url, "status": dados.get("status"), "titulo": dados.get("titulo"), "arquivo": str(arquivo)}
        # Anotação só com blocos de conteúdo: com list[Any] o SDK tenta serializar
        # a imagem como JSON e falha ("Unable to serialize unknown type: Image").
        return [TextContent(type="text", text=json.dumps(resumo, ensure_ascii=False)), Image(path=arquivo)]
