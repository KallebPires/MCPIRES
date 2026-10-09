"""Cofre local de segredos.

Dois formatos:
  - "arquivos": um arquivo 0600 por segredo numa pasta 0700 (dia 1).
  - "sops": um JSON criptografado com sops + age.

Regra: o valor de um segredo nunca sai daqui por uma ferramenta do MCP.
Só os nomes são listados; os valores entram em comandos por variável de
ambiente (`ambiente`) e são mascarados em qualquer saída (`mascarar`).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from .config import Config

NOME_VALIDO = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")
MASCARA = "***"
TAMANHO_MINIMO_MASCARA = 6


class ErroCofre(Exception):
    pass


def validar_nome(nome: str) -> str:
    if not NOME_VALIDO.match(nome):
        raise ErroCofre(f"nome de segredo inválido: {nome!r} (use MAIÚSCULAS, dígitos e _)")
    return nome


class Cofre:
    """Interface comum aos formatos."""

    def nomes(self) -> list[str]:
        raise NotImplementedError

    def obter(self, nome: str) -> str:
        """Uso interno do servidor. Nunca devolver isto numa ferramenta."""
        raise NotImplementedError

    def gravar(self, nome: str, valor: str) -> None:
        raise NotImplementedError

    def remover(self, nome: str) -> None:
        raise NotImplementedError

    def existe(self, nome: str) -> bool:
        return nome in self.nomes()

    def ambiente(self, nomes: list[str]) -> dict[str, str]:
        """Variáveis de ambiente {NOME: valor} para passar a um comando."""
        faltando = [n for n in nomes if not self.existe(n)]
        if faltando:
            raise ErroCofre(f"segredos inexistentes: {', '.join(faltando)}")
        return {n: self.obter(n) for n in nomes}

    def valores(self) -> list[str]:
        return [v for v in (self.obter(n) for n in self.nomes()) if len(v) >= TAMANHO_MINIMO_MASCARA]

    def mascarador(self):
        """Função que troca qualquer valor do cofre por ***. Lê o cofre uma vez só."""
        try:
            valores = sorted(self.valores(), key=len, reverse=True)
        except ErroCofre:
            valores = []

        def mascarar(texto: str) -> str:
            for valor in valores:
                texto = texto.replace(valor, MASCARA)
            return texto

        return mascarar

    def mascarar(self, texto: str) -> str:
        return self.mascarador()(texto)


class CofreArquivos(Cofre):
    def __init__(self, pasta: Path):
        self.pasta = pasta

    def _garantir_pasta(self) -> None:
        self.pasta.mkdir(parents=True, exist_ok=True)
        os.chmod(self.pasta, 0o700)

    def nomes(self) -> list[str]:
        if not self.pasta.is_dir():
            return []
        return sorted(p.name for p in self.pasta.iterdir() if p.is_file() and NOME_VALIDO.match(p.name))

    def obter(self, nome: str) -> str:
        arquivo = self.pasta / validar_nome(nome)
        if not arquivo.is_file():
            raise ErroCofre(f"segredo inexistente: {nome}")
        return arquivo.read_text(encoding="utf-8").rstrip("\n")

    def gravar(self, nome: str, valor: str) -> None:
        validar_nome(nome)
        if not valor:
            raise ErroCofre("valor vazio")
        self._garantir_pasta()
        fd, tmp = tempfile.mkstemp(dir=self.pasta, prefix=".tmp-")
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(valor)
            os.replace(tmp, self.pasta / nome)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def remover(self, nome: str) -> None:
        arquivo = self.pasta / validar_nome(nome)
        if not arquivo.is_file():
            raise ErroCofre(f"segredo inexistente: {nome}")
        arquivo.unlink()


class CofreSops(Cofre):
    """JSON plano {NOME: valor} criptografado com sops (age).

    O texto claro só existe em memória: entra e sai do sops por stdin/stdout,
    nunca por argumento de linha de comando (que aparece no `ps`).
    """

    def __init__(self, arquivo: Path, age_destinatario: str, binario: str = "sops"):
        self.arquivo = arquivo
        self.age_destinatario = age_destinatario
        self.binario = binario

    def _ler(self) -> dict[str, str]:
        if not self.arquivo.exists():
            return {}
        r = subprocess.run(
            [self.binario, "decrypt", "--input-type", "json", "--output-type", "json", str(self.arquivo)],
            capture_output=True,
        )
        if r.returncode != 0:
            raise ErroCofre("sops não conseguiu abrir o cofre (chave age ausente?)")
        return json.loads(r.stdout)

    def _escrever(self, dados: dict[str, str]) -> None:
        if not self.age_destinatario:
            raise ErroCofre("configure cofre.age_destinatario para gravar no cofre sops")
        r = subprocess.run(
            [self.binario, "encrypt", "--age", self.age_destinatario,
             "--input-type", "json", "--output-type", "json", "/dev/stdin"],
            input=json.dumps(dados).encode(),
            capture_output=True,
        )
        if r.returncode != 0:
            raise ErroCofre("sops falhou ao criptografar o cofre")
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.arquivo.parent, prefix=".tmp-")
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(r.stdout)
        os.replace(tmp, self.arquivo)

    def nomes(self) -> list[str]:
        return sorted(k for k in self._ler() if NOME_VALIDO.match(k))

    def obter(self, nome: str) -> str:
        dados = self._ler()
        if validar_nome(nome) not in dados:
            raise ErroCofre(f"segredo inexistente: {nome}")
        return str(dados[nome])

    def gravar(self, nome: str, valor: str) -> None:
        validar_nome(nome)
        if not valor:
            raise ErroCofre("valor vazio")
        dados = self._ler()
        dados[nome] = valor
        self._escrever(dados)

    def remover(self, nome: str) -> None:
        dados = self._ler()
        if validar_nome(nome) not in dados:
            raise ErroCofre(f"segredo inexistente: {nome}")
        del dados[nome]
        self._escrever(dados)


def abrir(cfg: Config) -> Cofre:
    if cfg.cofre_tipo == "arquivos":
        return CofreArquivos(cfg.cofre_pasta)
    if cfg.cofre_tipo == "sops":
        return CofreSops(cfg.cofre_arquivo_sops, cfg.cofre_age_destinatario)
    raise ErroCofre(f"tipo de cofre desconhecido: {cfg.cofre_tipo}")
