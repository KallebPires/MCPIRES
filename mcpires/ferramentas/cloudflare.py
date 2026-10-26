"""Cloudflare (plano grátis): inventário, DNS, publicar site/Worker, cache, erros e uso.

Custo zero é regra, não esperança:
  - tudo que muda algo na Cloudflare só age com confirmar=True;
  - o REST genérico recusa escrita em rotas de cobrança (assinaturas, billing,
    registro de domínio, balanceador, Argo...), mesmo com confirmar=True;
  - sites estáticos viram um Worker único (sem wrangler, sem R2), no limite
    de 3 MB do plano grátis;
  - cloudflare_uso lê o plano real da conta (grátis ou Workers Paid) e mostra
    uso e projeção contra o limite certo, com o custo que isso dá.
"""

from __future__ import annotations

import base64
import calendar
import json
import mimetypes
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

import httpx2
from mcp.server.mcpserver import MCPServer

from ..cofre import ErroCofre
from ..comum import Erro, Recursos, plano

TEMPO = 30.0
LIMITE_SITE = 2 * 1024 * 1024  # bruto; em base64 cabe nos 3 MB do Worker grátis
NOME_WORKER = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
DATA_COMPAT = "2024-09-23"
# rotas onde escrever pode gerar cobrança: nunca, nem com confirmar=True
ROTAS_PAGAS = re.compile(
    r"(subscription|billing|registrar|load_balanc|argo|rate_plan|/plan|spectrum|"
    r"waiting_rooms|stream|images/v1|r2/|workers-for-platforms|dispatch/namespaces)",
    re.I,
)

SERVIDOR_SITE = """\
const ARQUIVOS = __ARQUIVOS__;
function bytes(b64) {
  const s = atob(b64);
  const u = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) u[i] = s.charCodeAt(i);
  return u;
}
export default {
  async fetch(req) {
    let p = decodeURIComponent(new URL(req.url).pathname);
    if (p.endsWith("/")) p += "index.html";
    const a = ARQUIVOS[p] || ARQUIVOS[p + "/index.html"] || ARQUIVOS[p + ".html"];
    if (!a) {
      const nf = ARQUIVOS["/404.html"];
      return new Response(nf ? bytes(nf[1]) : "não encontrado", {
        status: 404,
        headers: { "content-type": nf ? nf[0] : "text/plain; charset=utf-8" },
      });
    }
    return new Response(bytes(a[1]), {
      headers: { "content-type": a[0], "cache-control": "public, max-age=300" },
    });
  },
};
"""


def empacotar_site(pasta: Path) -> str:
    """Transforma uma pasta estática num módulo de Worker que serve os arquivos."""
    if not (pasta / "index.html").is_file():
        raise Erro(f"a pasta precisa ter index.html: {pasta}")
    arquivos: dict[str, list[str]] = {}
    total = 0
    for arq in sorted(pasta.rglob("*")):
        rel = arq.relative_to(pasta)
        if not arq.is_file() or any(parte.startswith(".") for parte in rel.parts):
            continue
        dados = arq.read_bytes()
        total += len(dados)
        if total > LIMITE_SITE:
            raise Erro(f"site passa de {LIMITE_SITE // 1024} KB: não cabe no Worker grátis")
        tipo = mimetypes.guess_type(arq.name)[0] or "application/octet-stream"
        if tipo.startswith("text/") or tipo in ("application/javascript", "application/json", "image/svg+xml"):
            tipo += "; charset=utf-8"
        arquivos["/" + rel.as_posix()] = [tipo, base64.b64encode(dados).decode()]
    return SERVIDOR_SITE.replace("__ARQUIVOS__", json.dumps(arquivos))


def registrar(srv: MCPServer, rec: Recursos) -> None:
    cfg = rec.cfg
    fabrica = rec.http or httpx2.AsyncClient

    def _conta() -> str:
        if not cfg.cloudflare_conta:
            raise Erro("configure cloudflare.conta (Account ID, fica no painel da Cloudflare)")
        return cfg.cloudflare_conta

    def _cliente() -> Any:
        try:
            token = rec.cofre.obter(cfg.cloudflare_segredo)
        except ErroCofre:
            raise Erro(f"segredo {cfg.cloudflare_segredo} ausente; grave com: mcpires segredo gravar "
                       f"{cfg.cloudflare_segredo}") from None
        return fabrica(base_url=cfg.cloudflare_api, timeout=TEMPO,
                       headers={"Authorization": f"Bearer {token}", "User-Agent": "mcpires"})

    async def _pedir(metodo: str, caminho: str, **kw: Any) -> dict[str, Any]:
        async with _cliente() as c:
            r = await c.request(metodo, caminho, **kw)
        try:
            corpo = r.json()
        except ValueError:
            corpo = {"success": False, "errors": [{"message": r.text[:200]}]}
        if r.status_code >= 400 or corpo.get("success") is False:
            erros = "; ".join(f"{e.get('code', '')} {e.get('message', '')}".strip()
                              for e in corpo.get("errors") or []) or r.reason_phrase
            raise Erro(f"Cloudflare respondeu {r.status_code} em {metodo} {caminho}: {erros}")
        return corpo

    async def _listar(caminho: str, params: dict | None = None, maximo: int = 1000) -> list[dict]:
        itens: list[dict] = []
        pagina = 1
        while len(itens) < maximo:
            corpo = await _pedir("GET", caminho, params={**(params or {}), "page": pagina, "per_page": 100})
            lote = corpo.get("result") or []
            itens += lote
            info = corpo.get("result_info") or {}
            if not lote or pagina >= info.get("total_pages", 1):
                break
            pagina += 1
        return itens[:maximo]

    async def _graphql(consulta: str, variaveis: dict) -> dict:
        async with _cliente() as c:
            r = await c.post("/graphql", json={"query": consulta, "variables": variaveis})
        corpo = r.json() if r.content else {}
        if r.status_code >= 400 or corpo.get("errors"):
            msgs = "; ".join(e.get("message", "") for e in corpo.get("errors") or []) or str(r.status_code)
            raise Erro(f"GraphQL da Cloudflare: {msgs}")
        return corpo["data"]

    async def _zona(zona: str) -> dict:
        """Aceita nome (exemplo.com) ou id."""
        if re.fullmatch(r"[0-9a-f]{32}", zona):
            return (await _pedir("GET", f"/zones/{zona}"))["result"]
        achadas = await _listar("/zones", {"name": zona})
        if not achadas:
            raise Erro(f"zona não encontrada: {zona}")
        return achadas[0]

    async def _zona_do_host(hostname: str) -> dict:
        zonas = await _listar("/zones")
        candidatas = [z for z in zonas if hostname == z["name"] or hostname.endswith("." + z["name"])]
        if not candidatas:
            raise Erro(f"nenhuma zona da conta cobre {hostname}")
        return max(candidatas, key=lambda z: len(z["name"]))

    # ------------------------------------------------------------ inventário

    @srv.tool()
    async def cloudflare_inventario() -> dict[str, Any]:
        """Zonas (com plano), Workers, domínios de Workers e projetos Pages da conta."""
        conta = _conta()
        zonas = await _listar("/zones")
        scripts = (await _pedir("GET", f"/accounts/{conta}/workers/scripts"))["result"] or []
        dominios = (await _pedir("GET", f"/accounts/{conta}/workers/domains"))["result"] or []
        try:
            pages = (await _pedir("GET", f"/accounts/{conta}/pages/projects"))["result"] or []
        except Erro:
            pages = []  # token sem permissão de Pages: não é motivo para falhar o resto
        return {
            "zonas": [{"nome": z["name"], "id": z["id"], "status": z.get("status"),
                       "plano": (z.get("plan") or {}).get("name")} for z in zonas],
            "workers": [{"nome": s["id"], "modificado": s.get("modified_on")} for s in scripts],
            "dominios_de_workers": [{"hostname": d["hostname"], "worker": d["service"], "id": d["id"]}
                                    for d in dominios],
            "pages": [{"nome": p["name"], "dominios": p.get("domains", [])} for p in pages],
        }

    # ------------------------------------------------------------ DNS

    @srv.tool()
    async def cloudflare_dns_listar(zona: str, nome: str | None = None, tipo: str | None = None) -> dict[str, Any]:
        """Registros DNS de uma zona (nome ou id). Filtros opcionais por nome e tipo."""
        z = await _zona(zona)
        params = {k: v for k, v in {"name": nome, "type": tipo}.items() if v}
        regs = await _listar(f"/zones/{z['id']}/dns_records", params)
        return {"zona": z["name"], "registros": [
            {"id": r["id"], "tipo": r["type"], "nome": r["name"], "conteudo": r["content"],
             "proxied": r.get("proxied"), "ttl": r.get("ttl")} for r in regs]}

    @srv.tool()
    async def cloudflare_dns_salvar(zona: str, tipo: str, nome: str, conteudo: str, proxied: bool = False,
                                    ttl: int = 1, id: str | None = None, confirmar: bool = False) -> dict[str, Any]:
        """Cria (sem id) ou altera (com id) um registro DNS. Exige confirmar=True. Inversa: cloudflare_dns_apagar."""
        z = await _zona(zona)
        dados = {"type": tipo.upper(), "name": nome, "content": conteudo, "proxied": proxied, "ttl": ttl}
        antes = None
        if id:
            antes = (await _pedir("GET", f"/zones/{z['id']}/dns_records/{id}"))["result"]
        if not confirmar:
            return plano(f"{'alterar' if id else 'criar'} DNS {tipo.upper()} {nome} -> {conteudo} em {z['name']}",
                         novo=dados, atual=antes)
        if id:
            r = (await _pedir("PUT", f"/zones/{z['id']}/dns_records/{id}", json=dados))["result"]
        else:
            r = (await _pedir("POST", f"/zones/{z['id']}/dns_records", json=dados))["result"]
        return {"executado": True, "id": r["id"], "registro": dados, "anterior": antes}

    @srv.tool()
    async def cloudflare_dns_apagar(zona: str, id: str, confirmar: bool = False) -> dict[str, Any]:
        """Apaga um registro DNS. Exige confirmar=True. Devolve o registro apagado (para recriar)."""
        z = await _zona(zona)
        atual = (await _pedir("GET", f"/zones/{z['id']}/dns_records/{id}"))["result"]
        resumo = {"tipo": atual["type"], "nome": atual["name"], "conteudo": atual["content"],
                  "proxied": atual.get("proxied"), "ttl": atual.get("ttl")}
        if not confirmar:
            return plano(f"apagar DNS {atual['type']} {atual['name']} em {z['name']}", registro=resumo)
        await _pedir("DELETE", f"/zones/{z['id']}/dns_records/{id}")
        return {"executado": True, "apagado": resumo, "como_recriar": "cloudflare_dns_salvar com estes campos"}

    # ------------------------------------------------------------ publicar

    @srv.tool()
    async def cloudflare_publicar(nome: str, hostname: str, pasta: str | None = None, script: str | None = None,
                                  confirmar: bool = False) -> dict[str, Any]:
        """Publica um site estático (pasta com index.html, até 2 MB) ou um Worker (arquivo .js
        com `export default`) num subdomínio, ex.: hostname='site.seudominio.com'.

        Tudo no plano grátis: um Worker + domínio próprio do Worker (DNS e certificado
        automáticos). Exige confirmar=True. Inversa: cloudflare_despublicar.
        """
        conta = _conta()
        if not NOME_WORKER.match(nome):
            raise Erro("nome do Worker: minúsculas, dígitos e hífen")
        if (pasta is None) == (script is None):
            raise Erro("informe pasta (site estático) OU script (Worker .js)")
        if pasta:
            codigo = empacotar_site(Path(pasta).expanduser())
            tipo = "site"
        else:
            arq = Path(script).expanduser()
            if not arq.is_file():
                raise Erro(f"script inexistente: {arq}")
            codigo = arq.read_text(encoding="utf-8")
            tipo = "worker"
        tamanho = len(codigo.encode())
        if tamanho > 3 * 1024 * 1024:
            raise Erro("o Worker passa de 3 MB, limite do plano grátis")
        z = await _zona_do_host(hostname)
        if not confirmar:
            return plano(f"publicar {tipo} '{nome}' em https://{hostname}", zona=z["name"], bytes=tamanho,
                         custo="R$ 0 (Workers grátis: 100 mil requisições/dia)")
        metadados = {"main_module": "worker.js", "compatibility_date": DATA_COMPAT}
        await _pedir("PUT", f"/accounts/{conta}/workers/scripts/{nome}", files=[
            ("metadata", ("metadata.json", json.dumps(metadados), "application/json")),
            ("worker.js", ("worker.js", codigo, "application/javascript+module")),
        ])
        dominio = (await _pedir("PUT", f"/accounts/{conta}/workers/domains", json={
            "environment": "production", "hostname": hostname, "service": nome, "zone_id": z["id"],
        }))["result"]
        return {"executado": True, "url": f"https://{hostname}", "worker": nome, "tipo": tipo,
                "bytes": tamanho, "dominio_id": dominio.get("id")}

    @srv.tool()
    async def cloudflare_despublicar(nome: str, confirmar: bool = False) -> dict[str, Any]:
        """Tira do ar um Worker/site: remove os domínios dele e apaga o script. Exige confirmar=True."""
        conta = _conta()
        dominios = (await _pedir("GET", f"/accounts/{conta}/workers/domains", params={"service": nome}))["result"]
        dominios = [d for d in dominios or [] if d.get("service") == nome]
        if not confirmar:
            return plano(f"despublicar o Worker '{nome}'", dominios=[d["hostname"] for d in dominios])
        for d in dominios:
            await _pedir("DELETE", f"/accounts/{conta}/workers/domains/{d['id']}")
        await _pedir("DELETE", f"/accounts/{conta}/workers/scripts/{nome}")
        return {"executado": True, "worker": nome, "dominios_removidos": [d["hostname"] for d in dominios]}

    # ------------------------------------------------------------ cache

    @srv.tool()
    async def cloudflare_cache_limpar(zona: str, urls: list[str] | None = None, tudo: bool = False,
                                      confirmar: bool = False) -> dict[str, Any]:
        """Limpa o cache de uma zona: urls específicas ou tudo=True. Exige confirmar=True."""
        if bool(urls) == tudo:
            raise Erro("informe urls OU tudo=True")
        z = await _zona(zona)
        corpo = {"purge_everything": True} if tudo else {"files": urls}
        if not confirmar:
            return plano(f"limpar cache de {z['name']}", **corpo)
        await _pedir("POST", f"/zones/{z['id']}/purge_cache", json=corpo)
        return {"executado": True, "zona": z["name"], **corpo}

    # ------------------------------------------------------------ erros e uso

    @srv.tool()
    async def cloudflare_erros(horas: int = 24, zona: str | None = None) -> dict[str, Any]:
        """Erros das últimas `horas`: por Worker (sempre) e por rota com 5xx (se `zona` for dada)."""
        conta = _conta()
        if not 1 <= horas <= 72:
            raise Erro("horas entre 1 e 72")
        ate = datetime.now(timezone.utc).replace(microsecond=0)
        desde = ate - timedelta(hours=horas)
        variaveis = {"conta": conta, "desde": desde.isoformat(), "ate": ate.isoformat()}
        dados = await _graphql(
            "query($conta: String!, $desde: Time!, $ate: Time!) { viewer { accounts(filter: {accountTag: $conta}) {"
            " workersInvocationsAdaptive(limit: 100, filter: {datetime_geq: $desde, datetime_leq: $ate},"
            " orderBy: [sum_errors_DESC]) { sum { requests errors } dimensions { scriptName } } } } }",
            variaveis)
        por_worker: dict[str, dict[str, int]] = {}
        for g in dados["viewer"]["accounts"][0]["workersInvocationsAdaptive"]:
            w = por_worker.setdefault(g["dimensions"]["scriptName"], {"requisicoes": 0, "erros": 0})
            w["requisicoes"] += g["sum"]["requests"]
            w["erros"] += g["sum"]["errors"]
        resposta: dict[str, Any] = {"desde": desde.isoformat(), "ate": ate.isoformat(),
                                    "workers": [{"worker": k, **v} for k, v in
                                                sorted(por_worker.items(), key=lambda kv: -kv[1]["erros"])]}
        if zona:
            z = await _zona(zona)
            try:
                dz = await _graphql(
                    "query($zona: String!, $desde: Time!, $ate: Time!) { viewer { zones(filter: {zoneTag: $zona}) {"
                    " httpRequestsAdaptiveGroups(limit: 50, filter: {datetime_geq: $desde, datetime_leq: $ate,"
                    " edgeResponseStatus_geq: 500}, orderBy: [count_DESC]) {"
                    " count dimensions { clientRequestPath edgeResponseStatus } } } } }",
                    {"zona": z["id"], "desde": desde.isoformat(), "ate": ate.isoformat()})
                resposta["rotas_5xx"] = [
                    {"rota": g["dimensions"]["clientRequestPath"], "status": g["dimensions"]["edgeResponseStatus"],
                     "quantidade": g["count"]} for g in dz["viewer"]["zones"][0]["httpRequestsAdaptiveGroups"]]
            except Erro as e:
                resposta["rotas_5xx_indisponivel"] = str(e)  # o plano grátis limita alguns períodos
        return resposta

    @srv.tool()
    async def cloudflare_uso() -> dict[str, Any]:
        """Uso de Workers contra o plano REAL da conta, e o que isso custa.

        Lê a assinatura da conta: no Workers Paid compara o mês com os 10 milhões
        incluídos e projeta o fim do mês (passar disso é cobrado); no grátis compara
        o dia com as 100 mil diárias (passar disso dá erro, não cobrança).
        Também acusa zona fora do plano grátis.
        """
        conta = _conta()
        agora = datetime.now(timezone.utc).replace(microsecond=0)
        inicio_mes = agora.replace(day=1, hour=0, minute=0, second=0)
        try:
            assinaturas = (await _pedir("GET", f"/accounts/{conta}/subscriptions"))["result"] or []
            planos = sorted({(s.get("rate_plan") or {}).get("id", "") for s in assinaturas} - {""})
        except Erro:
            planos = None  # token sem Billing:Read
        dados = await _graphql(
            "query($conta: String!, $desde: Date!, $ate: Date!) { viewer { accounts(filter: {accountTag: $conta}) {"
            " workersInvocationsAdaptive(limit: 10000, filter: {date_geq: $desde, date_leq: $ate}) {"
            " sum { requests } dimensions { date } } } } }",
            {"conta": conta, "desde": inicio_mes.date().isoformat(), "ate": agora.date().isoformat()})
        grupos = dados["viewer"]["accounts"][0]["workersInvocationsAdaptive"]
        hoje = sum(g["sum"]["requests"] for g in grupos if g["dimensions"]["date"] == agora.date().isoformat())
        mes = sum(g["sum"]["requests"] for g in grupos)
        dias_mes = calendar.monthrange(agora.year, agora.month)[1]
        decorrido = max((agora - inicio_mes).total_seconds() / 86400, 1 / 24)
        projecao = round(mes / decorrido * dias_mes)
        zonas = await _listar("/zones")
        zonas_pagas = [z["name"] for z in zonas if "free" not in str((z.get("plan") or {}).get("name", "")).lower()]
        r: dict[str, Any] = {"planos_da_conta": planos, "workers_hoje": hoje, "workers_mes": mes,
                             "projecao_mes": projecao, "zonas_fora_do_plano_gratis": zonas_pagas}
        if planos is None:
            r["custo"] = "desconhecido: dê Account > Billing: Read ao token para eu ler o plano"
        elif "workers_paid" in planos:
            incluido = cfg.cloudflare_incluido_mensal_paid
            excedente = max(0, projecao - incluido)
            extra = round(excedente / 1_000_000 * cfg.cloudflare_preco_milhao_usd, 2)
            r |= {"plano_workers": "Workers Paid", "incluido_mes": incluido,
                  "uso_pct_mes": round(100 * mes / incluido, 1), "projecao_pct": round(100 * projecao / incluido, 1),
                  "custo": f"US$ 5/mês fixo (assinatura que já existe)"
                           + (f" + ~US$ {extra} de excedente projetado" if extra else "; sem excedente projetado"),
                  "observacao": "no Workers Paid passar do incluído é COBRADO, não bloqueado"}
        else:
            limite = cfg.cloudflare_limite_diario
            r |= {"plano_workers": "grátis", "limite_diario": limite,
                  "uso_pct_hoje": round(100 * hoje / limite, 1) if limite else None,
                  "custo": "R$ 0", "observacao": "no plano grátis, passar do limite diário dá erro, não cobrança"}
        if zonas_pagas:
            r["custo"] += f" | ATENÇÃO: zona em plano pago: {', '.join(zonas_pagas)}"
        return r

    # ------------------------------------------------------------ REST genérico

    @srv.tool()
    async def cloudflare_rest(metodo: Literal["GET", "POST", "PUT", "PATCH", "DELETE"], caminho: str,
                              corpo: dict[str, Any] | None = None, confirmar: bool = False) -> dict[str, Any]:
        """Chamada REST genérica na API da Cloudflare (caminho tipo /zones/<id>/settings).

        GET roda direto. Escrita exige confirmar=True e é recusada em rotas que podem
        gerar cobrança (assinaturas, billing, registro de domínio, balanceador, Argo...).
        """
        if not caminho.startswith("/") or "://" in caminho or ".." in caminho:
            raise Erro("caminho deve começar com / e ser relativo à API")
        if metodo != "GET":
            if ROTAS_PAGAS.search(caminho):
                raise Erro("rota que pode gerar cobrança: bloqueada (regra de custo zero)")
            if not confirmar:
                return plano(f"{metodo} {caminho}", corpo=corpo)
        r = await _pedir(metodo, caminho, json=corpo)
        return {"metodo": metodo, "caminho": caminho, "resultado": r.get("result"), "info": r.get("result_info")}
