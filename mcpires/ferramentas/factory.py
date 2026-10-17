"""A factory pelo MCP: despachar agente, pedir site, ver o quadro, rodar a fábrica.

A execução mora no GitHub Actions (.github/workflows/agente.yml e
pedido-site.yml), não nesta máquina: custo zero e nenhuma máquina para manter.
Estas ferramentas só criam as issues que acordam os workflows e leem o estado.
O quadro é o próprio GitHub (issues + execuções + PRs): nada de fila paralela
que possa divergir dele.

Criar issue e criar etiqueta mudam algo fora da máquina: só com confirmar=True.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer

from ..comum import Erro, Recursos, plano
from ..github_api import GitHub

ROTULOS = {
    "agente": ("5319e7", "Tarefa para o Claude Code (workflow agente.yml)"),
    "pedido-site": ("0e8a16", "Pedido de site da Fábrica (workflow pedido-site.yml)"),
    "ajuste": ("1d76db", "Ajuste em cliente existente (workflow ajuste.yml)"),
    "humano": ("d93f0b", "Precisa de decisão humana"),
}
WORKFLOWS = ("agente", "pedido-site", "ajuste", "deploy", "fabrica", "mcpires")
UFS = {"AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA", "PB", "PR",
       "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO"}
TEMPO_FABRICA = 600


def corpo_agente(objetivo: str, arquivos: list[str], aceite: str, contexto: str = "") -> str:
    """O formato de tarefa que funcionou nas 13 tasks mergeadas da referência:
    1 objetivo, arquivo-alvo, aceite medível, curto."""
    linhas = [f"Objetivo: {objetivo.strip()}"]
    if arquivos:
        linhas.append("Arquivos: " + ", ".join(arquivos))
    linhas.append(f"Aceite: {aceite.strip()}")
    if contexto.strip():
        linhas += ["", contexto.strip()]
    linhas += ["", "Leia o CLAUDE.md da raiz. Trabalhe numa branch e abra PR; nunca faça merge."]
    return "\n".join(linhas)


def corpo_pedido(campos: dict[str, str]) -> str:
    """Corpo no mesmo formato do formulário .github/ISSUE_TEMPLATE/pedido-site.yml,
    que é o que fabrica/lib/briefing.mjs sabe ler."""
    rotulos = [("nome", "Nome do negócio"), ("ramo", "Ramo"), ("cidade", "Cidade"), ("uf", "UF"),
               ("whatsapp", "WhatsApp"), ("servicos", "Serviços e preços"), ("diferenciais", "Diferenciais"),
               ("endereco", "Endereço"), ("instagram", "Instagram"), ("horario", "Horário"),
               ("referencias", "Sites de referência"), ("observacoes", "Observações")]
    partes = []
    for chave, rotulo in rotulos:
        valor = (campos.get(chave) or "").strip()
        partes.append(f"### {rotulo}\n\n{valor or '_No response_'}\n")
    return "\n".join(partes)


def registrar(srv: MCPServer, rec: Recursos) -> None:
    gh = GitHub(rec)
    cfg = rec.cfg

    @srv.tool()
    async def agente_despachar(objetivo: str, aceite: str, arquivos: list[str] | None = None,
                               contexto: str = "", titulo: str = "", repo: str | None = None,
                               confirmar: bool = False) -> dict[str, Any]:
        """Despacha uma tarefa para o agente (Claude Code no GitHub Actions): cria uma issue
        com a etiqueta "agente". Escreva objetivo curto, arquivos-alvo e um aceite medível.
        Inversa: github_issue_fechar. Sem confirmar=True só mostra o que faria."""
        r = gh.repo(repo)
        if len(objetivo.strip()) < 10 or len(aceite.strip()) < 5:
            raise Erro("objetivo (≥ 10 caracteres) e aceite (≥ 5) são obrigatórios: sem aceite medível o agente adivinha")
        corpo = corpo_agente(objetivo, arquivos or [], aceite, contexto)
        if len(corpo) > 4000:
            raise Erro(f"tarefa com {len(corpo)} caracteres; divida em tarefas menores (máx. 4000)")
        titulo = (titulo or objetivo.strip().splitlines()[0])[:120]
        if not confirmar:
            return plano(f"criar issue 'agente' em {r}: {titulo}", corpo=corpo)
        i = await gh.pedir("POST", f"/repos/{r}/issues", json={"title": titulo, "body": corpo, "labels": ["agente"]})
        return {"executado": True, "numero": i["number"], "link": i["html_url"],
                "proximo": "o workflow agente.yml começa em segundos; acompanhe com a ferramenta quadro"}

    @srv.tool()
    async def site_pedir(nome: str, ramo: str, cidade: str, uf: str, whatsapp: str, servicos: str,
                         diferenciais: str = "", endereco: str = "", instagram: str = "", horario: str = "",
                         referencias: str = "", observacoes: str = "", repo: str | None = None,
                         confirmar: bool = False) -> dict[str, Any]:
        """Pede um site à Fábrica: cria uma issue "pedido-site" no formato do formulário. O
        workflow gera o JSON do cliente, builda, avalia e abre um PR com o site. Use só dados
        reais do cliente. Inversa: github_issue_fechar. Sem confirmar=True só mostra o que faria."""
        r = gh.repo(repo)
        uf = uf.strip().upper()
        if uf not in UFS:
            raise Erro("uf deve ser a sigla de um estado (ex.: SC)")
        digitos = re.sub(r"\D", "", whatsapp)
        if len(digitos) not in (10, 11, 12, 13):
            raise Erro("whatsapp deve ter DDD + número (10 ou 11 dígitos, com ou sem 55)")
        campos = {"nome": nome, "ramo": ramo, "cidade": cidade, "uf": uf, "whatsapp": whatsapp,
                  "servicos": servicos, "diferenciais": diferenciais, "endereco": endereco,
                  "instagram": instagram, "horario": horario, "referencias": referencias,
                  "observacoes": observacoes}
        corpo = corpo_pedido(campos)
        titulo = f"Site: {nome.strip()}"[:120]
        if not confirmar:
            return plano(f"criar issue 'pedido-site' em {r}: {titulo}", corpo=corpo)
        i = await gh.pedir("POST", f"/repos/{r}/issues", json={"title": titulo, "body": corpo, "labels": ["pedido-site"]})
        return {"executado": True, "numero": i["number"], "link": i["html_url"],
                "proximo": "o workflow pedido-site.yml abre um PR com o site em alguns minutos"}

    @srv.tool()
    async def quadro(repo: str | None = None, limite: int = 15) -> dict[str, Any]:
        """O quadro da factory: issues abertas de agente/pedido-site/humano, últimas execuções
        dos workflows e PRs abertos. Só leitura."""
        r = gh.repo(repo)
        issues: dict[str, list[dict[str, Any]]] = {}
        for rotulo in ROTULOS:
            itens = await gh.pedir("GET", f"/repos/{r}/issues",
                                   params={"state": "open", "labels": rotulo, "per_page": min(limite, 100)})
            issues[rotulo] = [{"numero": i["number"], "titulo": i["title"], "link": i["html_url"],
                               "atualizado": i.get("updated_at")}
                              for i in itens if "pull_request" not in i][:limite]
        runs = await gh.pedir("GET", f"/repos/{r}/actions/runs", params={"per_page": 50})
        execucoes = [{"workflow": w.get("name"), "titulo": w.get("display_title"), "estado": w.get("status"),
                      "conclusao": w.get("conclusion"), "evento": w.get("event"), "link": w.get("html_url"),
                      "inicio": w.get("created_at")}
                     for w in runs.get("workflow_runs", []) if w.get("name") in WORKFLOWS][:limite]
        prs = await gh.pedir("GET", f"/repos/{r}/pulls", params={"state": "open", "per_page": min(limite, 100)})
        abertos = [{"numero": p["number"], "titulo": p["title"], "ramo": p["head"]["ref"], "link": p["html_url"]}
                   for p in prs][:limite]
        rodando = sum(1 for e in execucoes if e["estado"] in ("queued", "in_progress"))
        falhas = sum(1 for e in execucoes if e["conclusao"] == "failure")
        return {"repo": r, "resumo": {"rodando": rodando, "falhas_recentes": falhas,
                                      "issues_abertas": {k: len(v) for k, v in issues.items()},
                                      "prs_abertos": len(abertos)},
                "issues": issues, "execucoes": execucoes, "prs": abertos}

    @srv.tool()
    async def factory_preparar(repo: str | None = None, confirmar: bool = False) -> dict[str, Any]:
        """Confere e cria o que a factory precisa no repositório: as etiquetas agente,
        pedido-site e humano. Também tenta conferir se o segredo CLAUDE_CODE_OAUTH_TOKEN
        existe (sem ler o valor). Sem confirmar=True só mostra o que faria."""
        r = gh.repo(repo)
        faltando = []
        for nome in ROTULOS:
            if await gh.pedir("GET", f"/repos/{r}/labels/{nome}", aceitar=(404,)) is None:
                faltando.append(nome)
        segredo = await gh.pedir("GET", f"/repos/{r}/actions/secrets/CLAUDE_CODE_OAUTH_TOKEN", aceitar=(403, 404))
        estado_segredo = ("configurado" if segredo else
                          "ausente ou sem permissão para conferir (o token do MCP precisa de 'Secrets: read')")
        if not confirmar:
            return plano(f"criar etiquetas em {r}: {', '.join(faltando) or 'nenhuma'}",
                         etiquetas_faltando=faltando, segredo_claude=estado_segredo)
        for nome in faltando:
            cor, descricao = ROTULOS[nome]
            await gh.pedir("POST", f"/repos/{r}/labels", json={"name": nome, "color": cor, "description": descricao})
        return {"executado": True, "etiquetas_criadas": faltando, "segredo_claude": estado_segredo}

    @srv.tool()
    async def fabrica(acao: Literal["validar", "build", "avaliar", "novo", "fotos", "briefing"], alvo: str,
                      rapido: bool = True) -> dict[str, Any]:
        """Roda a CLI da Fábrica de Sites local (configure fabrica.pasta). alvo é o slug do
        cliente (ou o caminho do arquivo, em briefing). avaliar usa rapido=True por padrão
        (sem Lighthouse). Devolve a saída JSON da CLI e o código de saída
        (0 ok, 1 dado do cliente, 2 uso, 3 ambiente, 4 externo)."""
        if not cfg.fabrica_pasta:
            raise Erro("configure fabrica.pasta no config.toml (pasta fabrica/ deste repositório)")
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", alvo) and acao != "briefing":
            raise Erro("alvo deve ser um slug (letras minúsculas, números e hífen)")
        args = ["node", "bin/fabrica.mjs", acao, alvo, "--json"]
        if acao == "avaliar" and rapido:
            args.append("--rapido")
        proc = await asyncio.create_subprocess_exec(*args, cwd=str(cfg.fabrica_pasta),
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            saida, erro = await asyncio.wait_for(proc.communicate(), TEMPO_FABRICA)
        except asyncio.TimeoutError:
            proc.kill()
            raise Erro(f"fabrica {acao} passou de {TEMPO_FABRICA} s") from None
        texto = saida.decode(errors="replace").strip()
        try:
            dados: Any = json.loads(texto) if texto else None
        except ValueError:
            dados = texto[-4000:]
        return {"codigo": proc.returncode, "ok": proc.returncode == 0, "resultado": dados,
                "stderr": erro.decode(errors="replace")[-2000:]}
