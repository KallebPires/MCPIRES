"""E-commerce genérico (Nuvemshop e Shopify por REST): loja, produtos, pedidos e mudança em lote com desfazer.

Toda mudança em lote:
  1. lê o estado atual dos produtos afetados;
  2. sem confirmar=True, mostra antes -> depois;
  3. com confirmar=True, grava um snapshot (só os campos que vão mudar) e aplica;
  4. loja_desfazer(snapshot) devolve exatamente os valores de antes.

Campos normalizados (iguais nas duas plataformas):
  produto: nome, descricao, publicado, tags
  variante: preco, preco_promocional, sku, estoque (estoque só na Nuvemshop)
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any

import httpx2
from mcp.server.mcpserver import MCPServer

from ..cofre import ErroCofre
from ..comum import Erro, Recursos, plano

CAMPOS_PRODUTO = {"nome", "descricao", "publicado", "tags"}
CAMPOS_VARIANTE = {"preco", "preco_promocional", "sku", "estoque"}
SNAPSHOT_ID = re.compile(r"^[a-z0-9_-]+-\d{8}T\d{6}\d*Z$")


# ------------------------------------------------------------ adaptadores

class Nuvemshop:
    """API v1 da Nuvemshop/Tiendanube. Textos são multilíngues ({"pt": ...})."""

    def __init__(self, loja: dict, token: str, fabrica):
        self.base = f"https://api.nuvemshop.com.br/v1/{loja['loja_id']}"
        self.idioma = loja.get("idioma", "pt")
        self.cabecalhos = {"Authentication": f"bearer {token}",
                           "User-Agent": loja.get("user_agent", "mcpires (contato@exemplo.com)")}
        self.fabrica = fabrica

    async def pedir(self, metodo: str, caminho: str, **kw) -> Any:
        async with self.fabrica(base_url=self.base, timeout=60.0, headers=self.cabecalhos) as c:
            r = await c.request(metodo, caminho, **kw)
        if r.status_code >= 400:
            raise Erro(f"Nuvemshop respondeu {r.status_code} em {metodo} {caminho}: {r.text[:300]}")
        return r.json() if r.content else {}

    def _texto(self, valor: Any) -> Any:
        return valor.get(self.idioma) if isinstance(valor, dict) else valor

    def normalizar(self, p: dict) -> dict:
        return {
            "id": p["id"], "nome": self._texto(p.get("name")), "descricao": self._texto(p.get("description")),
            "publicado": p.get("published"), "tags": p.get("tags"),
            "variantes": [{"id": v["id"], "sku": v.get("sku"), "preco": v.get("price"),
                           "preco_promocional": v.get("promotional_price"), "estoque": v.get("stock")}
                          for v in p.get("variants", [])],
        }

    async def info(self) -> dict:
        s = await self.pedir("GET", "/store")
        return {"nome": self._texto(s.get("name")), "dominio": s.get("original_domain"), "moeda": s.get("main_currency"),
                "plano": s.get("plan_name")}

    async def produtos(self, pagina: int, por_pagina: int, busca: str | None) -> list[dict]:
        params: dict[str, Any] = {"page": pagina, "per_page": por_pagina}
        if busca:
            params["q"] = busca
        try:
            return [self.normalizar(p) for p in await self.pedir("GET", "/products", params=params)]
        except Erro as e:
            if " 404 " in str(e):  # a Nuvemshop responde 404 para página vazia
                return []
            raise

    async def produto(self, pid: int) -> dict:
        return self.normalizar(await self.pedir("GET", f"/products/{pid}"))

    async def pedidos(self, status: str | None, desde: str | None, pagina: int) -> list[dict]:
        params: dict[str, Any] = {"page": pagina, "per_page": 50}
        if status:
            params["status"] = status
        if desde:
            params["created_at_min"] = desde
        try:
            itens = await self.pedir("GET", "/orders", params=params)
        except Erro as e:
            if " 404 " in str(e):
                return []
            raise
        return [{"id": o["id"], "numero": o.get("number"), "status": o.get("status"),
                 "pagamento": o.get("payment_status"), "envio": o.get("shipping_status"),
                 "total": o.get("total"), "cliente": (o.get("customer") or {}).get("name"),
                 "criado": o.get("created_at")} for o in itens]

    async def aplicar(self, pid: int, vid: int | None, campos: dict) -> None:
        if vid is None:
            mapa = {"nome": "name", "descricao": "description", "publicado": "published", "tags": "tags"}
            corpo = {mapa[k]: ({self.idioma: v} if k in ("nome", "descricao") else v) for k, v in campos.items()}
            await self.pedir("PUT", f"/products/{pid}", json=corpo)
        else:
            mapa = {"preco": "price", "preco_promocional": "promotional_price", "sku": "sku", "estoque": "stock"}
            await self.pedir("PUT", f"/products/{pid}/variants/{vid}", json={mapa[k]: v for k, v in campos.items()})


class Shopify:
    """Admin REST API da Shopify (app personalizado da loja)."""

    def __init__(self, loja: dict, token: str, fabrica):
        self.base = f"https://{loja['dominio']}/admin/api/{loja.get('versao', '2025-01')}"
        self.cabecalhos = {"X-Shopify-Access-Token": token}
        self.fabrica = fabrica

    async def pedir(self, metodo: str, caminho: str, **kw) -> Any:
        async with self.fabrica(base_url=self.base, timeout=60.0, headers=self.cabecalhos) as c:
            r = await c.request(metodo, caminho, **kw)
        if r.status_code >= 400:
            raise Erro(f"Shopify respondeu {r.status_code} em {metodo} {caminho}: {r.text[:300]}")
        return r.json() if r.content else {}

    def normalizar(self, p: dict) -> dict:
        return {
            "id": p["id"], "nome": p.get("title"), "descricao": p.get("body_html"),
            "publicado": p.get("status") == "active", "tags": p.get("tags"),
            "variantes": [{"id": v["id"], "sku": v.get("sku"), "preco": v.get("price"),
                           "preco_promocional": v.get("compare_at_price"), "estoque": v.get("inventory_quantity")}
                          for v in p.get("variants", [])],
        }

    async def info(self) -> dict:
        s = (await self.pedir("GET", "/shop.json"))["shop"]
        return {"nome": s.get("name"), "dominio": s.get("domain"), "moeda": s.get("currency"),
                "plano": s.get("plan_name")}

    async def produtos(self, pagina: int, por_pagina: int, busca: str | None) -> list[dict]:
        if pagina != 1:
            raise Erro("na Shopify a paginação é por cursor; use busca para filtrar")
        params: dict[str, Any] = {"limit": min(por_pagina, 250)}
        if busca:
            params["title"] = busca
        return [self.normalizar(p) for p in (await self.pedir("GET", "/products.json", params=params))["products"]]

    async def produto(self, pid: int) -> dict:
        return self.normalizar((await self.pedir("GET", f"/products/{pid}.json"))["product"])

    async def pedidos(self, status: str | None, desde: str | None, pagina: int) -> list[dict]:
        params: dict[str, Any] = {"status": status or "any", "limit": 50}
        if desde:
            params["created_at_min"] = desde
        itens = (await self.pedir("GET", "/orders.json", params=params))["orders"]
        return [{"id": o["id"], "numero": o.get("order_number"), "status": o.get("financial_status"),
                 "pagamento": o.get("financial_status"), "envio": o.get("fulfillment_status"),
                 "total": o.get("total_price"), "cliente": ((o.get("customer") or {}).get("first_name")),
                 "criado": o.get("created_at")} for o in itens]

    async def aplicar(self, pid: int, vid: int | None, campos: dict) -> None:
        if vid is None:
            corpo: dict[str, Any] = {"id": pid}
            for k, v in campos.items():
                if k == "publicado":
                    corpo["status"] = "active" if v else "draft"
                else:
                    corpo[{"nome": "title", "descricao": "body_html", "tags": "tags"}[k]] = v
            await self.pedir("PUT", f"/products/{pid}.json", json={"product": corpo})
        else:
            if "estoque" in campos:
                raise Erro("estoque na Shopify é por local (inventory_levels): não suportado aqui")
            mapa = {"preco": "price", "preco_promocional": "compare_at_price", "sku": "sku"}
            await self.pedir("PUT", f"/variants/{vid}.json",
                             json={"variant": {"id": vid, **{mapa[k]: v for k, v in campos.items()}}})


# ------------------------------------------------------------ ferramentas

def registrar(srv: MCPServer, rec: Recursos) -> None:
    cfg = rec.cfg
    fabrica = rec.http or httpx2.AsyncClient

    def _loja(nome: str) -> Nuvemshop | Shopify:
        if nome not in cfg.lojas:
            conhecidas = ", ".join(sorted(cfg.lojas)) or "nenhuma (configure [lojas.<nome>])"
            raise Erro(f"loja desconhecida: {nome}. Conhecidas: {conhecidas}")
        loja = cfg.lojas[nome]
        try:
            token = rec.cofre.obter(loja["segredo"])
        except (ErroCofre, KeyError):
            raise Erro(f"segredo da loja {nome} ausente (lojas.{nome}.segredo no config + cofre)") from None
        classe = {"nuvemshop": Nuvemshop, "shopify": Shopify}.get(loja.get("plataforma", ""))
        if not classe:
            raise Erro("plataforma deve ser nuvemshop ou shopify")
        return classe(loja, token, fabrica)

    def _validar(mudancas: list[dict]) -> list[tuple[int, int | None, dict]]:
        saida = []
        for m in mudancas:
            pid, vid, campos = m.get("produto"), m.get("variante"), m.get("campos") or {}
            permitidos = CAMPOS_VARIANTE if vid is not None else CAMPOS_PRODUTO
            if not isinstance(pid, int) or not campos or set(campos) - permitidos:
                raise Erro(f"mudança inválida {m}: campos de {'variante' if vid is not None else 'produto'} "
                           f"aceitos: {sorted(permitidos)}")
            saida.append((pid, vid, campos))
        if not saida:
            raise Erro("nenhuma mudança")
        return saida

    async def _antes(adaptador, itens: list[tuple[int, int | None, dict]]) -> list[dict]:
        cache: dict[int, dict] = {}
        antes = []
        for pid, vid, campos in itens:
            if pid not in cache:
                cache[pid] = await adaptador.produto(pid)
            alvo = cache[pid]
            if vid is not None:
                alvo = next((v for v in alvo["variantes"] if v["id"] == vid), None)
                if alvo is None:
                    raise Erro(f"variante {vid} não existe no produto {pid}")
            antes.append({"produto": pid, "variante": vid, "campos": {k: alvo.get(k) for k in campos}})
        return antes

    async def _aplicar_lista(adaptador, itens: list[dict]) -> tuple[list, list]:
        ok, falhas = [], []
        for m in itens:
            try:
                await adaptador.aplicar(m["produto"], m.get("variante"), m["campos"])
                ok.append(m)
            except Erro as e:
                falhas.append({**m, "erro": str(e)})
        return ok, falhas

    @srv.tool()
    async def loja_info(loja: str) -> dict[str, Any]:
        """Dados da loja (nome, domínio, moeda, plano)."""
        return await _loja(loja).info()

    @srv.tool()
    async def loja_produtos(loja: str, pagina: int = 1, por_pagina: int = 50, busca: str | None = None) -> dict[str, Any]:
        """Produtos com variantes (preço, promoção, sku, estoque), no formato normalizado."""
        return {"loja": loja, "pagina": pagina,
                "produtos": await _loja(loja).produtos(pagina, min(por_pagina, 200), busca)}

    @srv.tool()
    async def loja_pedidos(loja: str, status: str | None = None, desde: str | None = None,
                           pagina: int = 1) -> dict[str, Any]:
        """Pedidos (status opcional; desde em ISO 8601, ex.: 2026-10-01)."""
        return {"loja": loja, "pedidos": await _loja(loja).pedidos(status, desde, pagina)}

    @srv.tool()
    async def loja_aplicar(loja: str, mudancas: list[dict[str, Any]], confirmar: bool = False) -> dict[str, Any]:
        """Aplica mudanças em lote, com snapshot antes. Sem confirmar=True só mostra antes -> depois.

        mudancas: [{"produto": 123, "campos": {"publicado": false}},
                   {"produto": 123, "variante": 456, "campos": {"preco": "99.90"}}]
        Inversa: loja_desfazer(loja, snapshot).
        """
        adaptador = _loja(loja)
        itens = _validar(mudancas)
        antes = await _antes(adaptador, itens)
        depois = [{"produto": p, "variante": v, "campos": c} for p, v, c in itens]
        if not confirmar:
            return plano(f"aplicar {len(itens)} mudança(s) na loja {loja}", antes=antes, depois=depois)
        carimbo = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        snapshot = f"{loja}-{carimbo}"
        cfg.snapshots.mkdir(parents=True, exist_ok=True)
        (cfg.snapshots / f"{snapshot}.json").write_text(
            json.dumps({"loja": loja, "criado": carimbo, "antes": antes, "depois": depois}, ensure_ascii=False),
            encoding="utf-8")
        ok, falhas = await _aplicar_lista(adaptador, depois)
        return {"executado": True, "snapshot": snapshot, "aplicadas": len(ok), "falhas": falhas,
                "como_desfazer": f"loja_desfazer(loja='{loja}', snapshot='{snapshot}', confirmar=True)"}

    @srv.tool()
    async def loja_desfazer(loja: str, snapshot: str, confirmar: bool = False) -> dict[str, Any]:
        """Volta os campos de um loja_aplicar aos valores do snapshot. Exige confirmar=True."""
        if not SNAPSHOT_ID.match(snapshot):
            raise Erro("id de snapshot inválido")
        arquivo = cfg.snapshots / f"{snapshot}.json"
        if not arquivo.exists():
            raise Erro(f"snapshot não encontrado: {snapshot}")
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        if dados["loja"] != loja:
            raise Erro(f"o snapshot é da loja {dados['loja']}")
        if not confirmar:
            return plano(f"desfazer {len(dados['antes'])} mudança(s) do snapshot {snapshot}", voltar_para=dados["antes"])
        ok, falhas = await _aplicar_lista(_loja(loja), dados["antes"])
        return {"executado": True, "restauradas": len(ok), "falhas": falhas}

    @srv.tool()
    def loja_snapshots(loja: str | None = None) -> dict[str, Any]:
        """Snapshots salvos (mais novos primeiro), com quantas mudanças cada um tem."""
        pasta = cfg.snapshots
        itens = []
        for arq in sorted(pasta.glob("*.json"), reverse=True) if pasta.is_dir() else []:
            dados = json.loads(arq.read_text(encoding="utf-8"))
            if loja and dados["loja"] != loja:
                continue
            itens.append({"snapshot": arq.stem, "loja": dados["loja"], "mudancas": len(dados["antes"])})
        return {"snapshots": itens}
