"""Cliente HTTP com token do cofre, base de todas as integrações (GitHub,
Cloudflare, Google, Meta, Evolution/WhatsApp).

Um lugar só sabe: ler o segredo do cofre (e dizer como gravá-lo se faltar),
montar o cliente trocável em teste (rec.http) e transformar erro HTTP numa
mensagem curta, sem ecoar o token.
"""

from __future__ import annotations

from typing import Any

import httpx2

from .cofre import ErroCofre
from .comum import Erro, Recursos

TEMPO = 30.0


class Api:
    nome = "API"
    base_url = ""
    segredo = ""

    def __init__(self, rec: Recursos):
        self.rec = rec
        self.cfg = rec.cfg
        self._fabrica = rec.http or httpx2.AsyncClient

    def token(self) -> str:
        try:
            return self.rec.cofre.obter(self.segredo)
        except ErroCofre:
            raise Erro(f"segredo {self.segredo} ausente; grave com: mcpires segredo gravar {self.segredo}") from None

    def cabecalhos(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}", "User-Agent": "mcpires"}

    def cliente(self) -> Any:
        return self._fabrica(base_url=self.base_url, timeout=TEMPO, headers=self.cabecalhos(self.token()))

    def mensagem_erro(self, r: Any) -> str:
        try:
            dados = r.json()
        except ValueError:
            return r.text[:200]
        if isinstance(dados, dict):
            if dados.get("message"):
                return str(dados["message"])
            erros = dados.get("errors") or dados.get("error")
            if isinstance(erros, list):
                return "; ".join(str(e.get("message", e)) if isinstance(e, dict) else str(e) for e in erros)[:300]
            if isinstance(erros, dict):
                return str(erros.get("message", erros))[:300]
        return str(dados)[:200]

    async def pedir(self, metodo: str, caminho: str, *, aceitar: tuple[int, ...] = (), **kw: Any) -> Any:
        async with self.cliente() as c:
            r = await c.request(metodo, caminho, **kw)
        if r.status_code in aceitar:
            return None
        if r.status_code >= 400:
            raise Erro(f"{self.nome} respondeu {r.status_code} em {metodo} {caminho}: {self.mensagem_erro(r)}")
        return r.json() if r.content else {}
