"""Token de acesso Google a partir da chave de conta de serviço guardada no cofre.

Sem SDK do Google: monta o JWT (RS256), troca por um access token no
endpoint OAuth e guarda em memória até perto de expirar. A chave nunca
sai do processo nem vai para disco fora do cofre.
"""

from __future__ import annotations

import json
import time
from typing import Any, Callable

import jwt

from .cofre import Cofre, ErroCofre
from .comum import Erro

URL_TOKEN = "https://oauth2.googleapis.com/token"


class ContaServico:
    def __init__(self, cofre: Cofre, segredo: str, fabrica: Callable[..., Any], escopos: list[str]):
        self.cofre = cofre
        self.segredo = segredo
        self.fabrica = fabrica
        self.escopos = escopos
        self._token: str | None = None
        self._expira = 0.0

    def _chave(self) -> dict[str, Any]:
        try:
            dados = json.loads(self.cofre.obter(self.segredo))
        except ErroCofre:
            raise Erro(f"segredo {self.segredo} ausente; grave o JSON da conta de serviço com: "
                       f"mcpires segredo gravar {self.segredo} < chave.json") from None
        except ValueError:
            raise Erro(f"o segredo {self.segredo} não é um JSON de conta de serviço") from None
        if dados.get("type") != "service_account":
            raise Erro(f"o segredo {self.segredo} não é uma chave de conta de serviço")
        return dados

    def email(self) -> str:
        return self._chave()["client_email"]

    async def token(self) -> str:
        if self._token and time.time() < self._expira - 60:
            return self._token
        chave = self._chave()
        agora = int(time.time())
        afirmacao = jwt.encode(
            {"iss": chave["client_email"], "scope": " ".join(self.escopos),
             "aud": chave.get("token_uri", URL_TOKEN), "iat": agora, "exp": agora + 3600},
            chave["private_key"], algorithm="RS256", headers={"kid": chave.get("private_key_id")},
        )
        async with self.fabrica(timeout=30.0) as c:
            r = await c.post(chave.get("token_uri", URL_TOKEN), data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": afirmacao})
        if r.status_code != 200:
            raise Erro(f"Google recusou a conta de serviço ({r.status_code}): {r.text[:200]}")
        corpo = r.json()
        self._token = corpo["access_token"]
        self._expira = time.time() + int(corpo.get("expires_in", 3600))
        return self._token
