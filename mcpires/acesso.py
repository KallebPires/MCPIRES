"""Tokens de acesso com nome (um por cliente/dispositivo).

No disco fica só o SHA-256 de cada token (arquivo 0600); o token em si é
mostrado uma única vez, na criação, pelo CLI local. A conferência percorre
todos os tokens com hmac.compare_digest, sem sair cedo, para que o tempo de
resposta não diga nada sobre qual token chegou perto.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import tempfile
from pathlib import Path

NOME_VALIDO = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,39}$")


class ErroToken(Exception):
    pass


def _resumo(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Tokens:
    def __init__(self, arquivo: Path):
        self.arquivo = arquivo

    def _ler(self) -> dict[str, str]:
        if not self.arquivo.exists():
            return {}
        return json.loads(self.arquivo.read_text(encoding="utf-8"))

    def _escrever(self, dados: dict[str, str]) -> None:
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.arquivo.parent, prefix=".tmp-")
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(dados, f, indent=2, sort_keys=True)
        os.replace(tmp, self.arquivo)

    def nomes(self) -> list[str]:
        return sorted(self._ler())

    def criar(self, nome: str) -> str:
        if not NOME_VALIDO.match(nome):
            raise ErroToken("nome inválido (minúsculas, dígitos, . _ -)")
        dados = self._ler()
        if nome in dados:
            raise ErroToken(f"já existe um token chamado {nome}; revogue antes")
        token = secrets.token_urlsafe(32)
        dados[nome] = _resumo(token)
        self._escrever(dados)
        return token

    def revogar(self, nome: str) -> None:
        dados = self._ler()
        if nome not in dados:
            raise ErroToken(f"token inexistente: {nome}")
        del dados[nome]
        self._escrever(dados)

    def conferir(self, token: str | None) -> str | None:
        """Devolve o nome do token, ou None. Tempo constante no número de tokens."""
        if not token:
            return None
        recebido = _resumo(token)
        achado = None
        for nome, guardado in self._ler().items():
            if hmac.compare_digest(recebido, guardado):
                achado = nome
        return achado
