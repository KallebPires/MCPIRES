"""Servidor HTTP falso genérico para testar integrações sem rede."""

import httpx2


class HttpFalso:
    def __init__(self, token: str | None = None):
        self.token = token
        self.pedidos: list[httpx2.Request] = []
        self.rotas: dict[tuple[str, str], tuple[int, object]] = {}

    def rota(self, metodo, caminho, corpo, status=200):
        self.rotas[(metodo, caminho)] = (status, corpo)

    def __call__(self, req: httpx2.Request) -> httpx2.Response:
        self.pedidos.append(req)
        if self.token is not None and req.url.path not in ("/token",):
            assert req.headers.get("authorization") == f"Bearer {self.token}", req.headers.get("authorization")
        chave = (req.method, req.url.path)
        if chave not in self.rotas:
            return httpx2.Response(404, json={"message": f"rota falsa ausente: {chave}"})
        status, corpo = self.rotas[chave]
        return httpx2.Response(status, json=corpo)

    def fabrica(self, **kw):
        return httpx2.AsyncClient(transport=httpx2.MockTransport(self), **kw)
