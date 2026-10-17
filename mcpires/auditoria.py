"""Log de auditoria em JSONL: uma linha por chamada de ferramenta.

Campos: data, ferramenta, token (nome, nunca o valor), duracao_ms, ok, erro
e argumentos resumidos. O resumo descarta segredos e conteúdo de arquivo.
"""

from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# argumentos cujo valor nunca vai pro log
SENSIVEIS = re.compile(r"(token|senha|password|secret|segredo_valor|chave|key|auth|credencial)", re.I)
# argumentos que são conteúdo (vão como tamanho)
CONTEUDO = re.compile(r"^(conteudo|content|corpo_arquivo|dados)$", re.I)
MAX_TEXTO = 200


def resumir(valor: Any, chave: str = "") -> Any:
    if chave and SENSIVEIS.search(chave):
        return "[omitido]"
    if chave and CONTEUDO.match(chave):
        tamanho = len(valor.encode()) if isinstance(valor, str) else len(json.dumps(valor, default=str))
        return f"[{tamanho} bytes]"
    if isinstance(valor, str):
        return valor if len(valor) <= MAX_TEXTO else valor[:MAX_TEXTO] + f"…(+{len(valor) - MAX_TEXTO})"
    if isinstance(valor, dict):
        return {k: resumir(v, k) for k, v in valor.items()}
    if isinstance(valor, list):
        itens = [resumir(v) for v in valor[:20]]
        return itens + ([f"…(+{len(valor) - 20})"] if len(valor) > 20 else [])
    return valor


def _mascarar_textos(valor: Any, mascarar) -> Any:
    """Mascara cada string ANTES de resumir e de virar JSON.

    Mascarar o JSON pronto falhava em dois casos: o resumo corta em 200
    caracteres (sobrava o começo do segredo) e o json.dumps escapa aspas e
    quebras de linha (o segredo escapado não casa mais com o valor do cofre).
    """
    if isinstance(valor, str):
        return mascarar(valor)
    if isinstance(valor, dict):
        return {k: _mascarar_textos(v, mascarar) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_mascarar_textos(v, mascarar) for v in valor]
    return valor


class Auditoria:
    def __init__(self, arquivo: Path, mascarar=None):
        self.arquivo = arquivo
        self._trava = threading.Lock()
        self._mascarar = mascarar or (lambda t: t)

    def registrar(self, *, ferramenta: str, token: str | None, duracao_ms: float,
                  ok: bool, argumentos: dict[str, Any] | None, erro: str | None = None) -> None:
        linha = {
            "data": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "ferramenta": ferramenta,
            "token": token,
            "duracao_ms": round(duracao_ms, 1),
            "ok": ok,
            "argumentos": resumir(_mascarar_textos(argumentos or {}, self._mascarar)),
        }
        if erro:
            linha["erro"] = self._mascarar(erro)[:500]
        texto = self._mascarar(json.dumps(linha, ensure_ascii=False, default=str))
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        with self._trava, open(self.arquivo, "a", encoding="utf-8") as f:
            f.write(texto + "\n")
