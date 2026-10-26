"""Configuração: um arquivo config.toml + variáveis de ambiente.

Ordem de precedência (a última vence):
  1. padrões abaixo
  2. config.toml (MCPIRES_CONFIG, ou $MCPIRES_HOME/config.toml)
  3. variáveis MCPIRES__SECAO__CHAVE=valor (valor em JSON quando der, senão texto)

Nada de projeto, domínio ou conta escrito no código: tudo vem daqui.
"""

from __future__ import annotations

import json
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PREFIXO_ENV = "MCPIRES__"
# tipos de recurso Terraform que o apply aceita (o resto pode custar dinheiro)
PREFIXOS_GRATIS = ["cloudflare_", "random_", "null_", "local_", "time_", "terraform_data", "tls_"]


def _caminho(valor: str | Path, base: Path) -> Path:
    p = Path(str(valor)).expanduser()
    return p if p.is_absolute() else (base / p)


def _valor_env(texto: str) -> Any:
    try:
        return json.loads(texto)
    except ValueError:
        return texto


def _aplicar_env(bruto: dict[str, Any], ambiente: dict[str, str]) -> None:
    for chave, texto in ambiente.items():
        if not chave.startswith(PREFIXO_ENV):
            continue
        partes = [p.lower() for p in chave[len(PREFIXO_ENV):].split("__") if p]
        if not partes:
            continue
        alvo = bruto
        for parte in partes[:-1]:
            alvo = alvo.setdefault(parte, {})
        alvo[partes[-1]] = _valor_env(texto)


@dataclass
class Config:
    home: Path
    # servidor
    host: str = "127.0.0.1"
    porta: int = 8765
    dominio: str = ""
    # arquivos de estado
    trava: Path = Path()
    tokens: Path = Path()
    auditoria: Path = Path()
    lixeira: Path = Path()
    # cofre
    cofre_tipo: str = "arquivos"
    cofre_pasta: Path = Path()
    cofre_arquivo_sops: Path = Path()
    cofre_age_destinatario: str = ""
    # máquina
    pasta_padrao: Path = Path()
    servicos: list[str] = field(default_factory=list)
    discos: list[str] = field(default_factory=lambda: ["/"])
    caminhos_bloqueados: list[Path] = field(default_factory=list)
    # áreas de trabalho
    areas_raiz: Path = Path()
    backups: Path = Path()
    repos: dict[str, Path] = field(default_factory=dict)
    # memória
    memoria_pasta: Path = Path()
    # lastro (Oracle Always Free)
    amostras: Path = Path()
    lastro_alvo_pct: float = 25.0
    lastro_intervalo_s: float = 30.0
    lastro_amostra_s: float = 300.0
    lastro_limite_pct: float = 20.0
    # cloudflare
    cloudflare_api: str = "https://api.cloudflare.com/client/v4"
    cloudflare_segredo: str = "CLOUDFLARE_API_TOKEN"
    cloudflare_conta: str = ""
    cloudflare_limite_diario: int = 100_000
    cloudflare_incluido_mensal_paid: int = 10_000_000
    cloudflare_preco_milhao_usd: float = 0.30
    # terraform
    terraform_binario: str = "terraform"
    terraform_projetos: dict[str, Path] = field(default_factory=dict)
    terraform_segredos: list[str] = field(default_factory=lambda: ["CLOUDFLARE_API_TOKEN"])
    terraform_prefixos_gratis: list[str] = field(default_factory=list)
    # google (search console)
    google_segredo: str = "GOOGLE_SA_JSON"
    # meta
    meta_segredo: str = "META_TOKEN"
    meta_versao: str = "v23.0"
    meta_pagina: str = ""
    meta_instagram: str = ""
    meta_catalogo: str = ""
    # navegador
    navegador_executavel: str = ""
    navegador_sessoes: Path = Path()
    capturas: Path = Path()
    # telefonia (twilio)
    twilio_sid_segredo: str = "TWILIO_ACCOUNT_SID"
    twilio_token_segredo: str = "TWILIO_AUTH_TOKEN"
    telefonia_permitir_gasto: bool = False
    telefonia_teto_mensal_usd: float = 0.0
    # lojas
    lojas: dict[str, dict] = field(default_factory=dict)
    snapshots: Path = Path()
    # eventos, quadro, ollama
    ticketmaster_segredo: str = "TICKETMASTER_KEY"
    quadro: Path = Path()
    quadro_colunas: list[str] = field(default_factory=lambda: ["a_fazer", "fazendo", "feito"])
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_banco: Path = Path()
    ollama_tempo_s: float = 1800.0
    ollama_max_simultaneas: int = 2
    # github
    github_api: str = "https://api.github.com"
    github_segredo: str = "GITHUB_TOKEN"
    github_repo_padrao: str = ""

    @property
    def hosts_permitidos(self) -> list[str]:
        hosts = [f"127.0.0.1:{self.porta}", f"localhost:{self.porta}", "127.0.0.1", "localhost"]
        if self.dominio:
            hosts += [self.dominio, f"{self.dominio}:443"]
        return hosts

    def bloqueados(self) -> list[Path]:
        """Caminhos que nenhuma ferramenta de arquivo pode ler ou escrever."""
        base = [self.cofre_pasta, self.tokens, self.cofre_arquivo_sops, self.navegador_sessoes]
        return [p.resolve() for p in base + list(self.caminhos_bloqueados)]


def carregar(ambiente: dict[str, str] | None = None) -> Config:
    ambiente = dict(os.environ if ambiente is None else ambiente)
    home = Path(ambiente.get("MCPIRES_HOME", "~/.mcpires")).expanduser()
    arquivo = Path(ambiente.get("MCPIRES_CONFIG", home / "config.toml")).expanduser()

    bruto: dict[str, Any] = {}
    if arquivo.exists():
        bruto = tomllib.loads(arquivo.read_text(encoding="utf-8"))
    _aplicar_env(bruto, ambiente)

    srv = bruto.get("servidor", {})
    est = bruto.get("estado", {})
    cof = bruto.get("cofre", {})
    maq = bruto.get("maquina", {})
    are = bruto.get("areas", {})
    mem = bruto.get("memoria", {})
    gh = bruto.get("github", {})
    la = bruto.get("lastro", {})
    cf = bruto.get("cloudflare", {})
    tf = bruto.get("terraform", {})
    go = bruto.get("google", {})
    me = bruto.get("meta", {})
    na = bruto.get("navegador", {})
    te = bruto.get("telefonia", {})
    ev = bruto.get("ticketmaster", {})
    qu = bruto.get("quadro", {})
    ol = bruto.get("ollama", {})

    return Config(
        home=home,
        host=str(srv.get("host", "127.0.0.1")),
        porta=int(srv.get("porta", 8765)),
        dominio=str(srv.get("dominio", "")),
        trava=_caminho(est.get("trava", "DESLIGADO"), home),
        tokens=_caminho(est.get("tokens", "tokens.json"), home),
        auditoria=_caminho(est.get("auditoria", "auditoria.jsonl"), home),
        lixeira=_caminho(est.get("lixeira", "lixeira"), home),
        cofre_tipo=str(cof.get("tipo", "arquivos")),
        cofre_pasta=_caminho(cof.get("pasta", "cofre"), home),
        cofre_arquivo_sops=_caminho(cof.get("arquivo_sops", "cofre.sops.json"), home),
        cofre_age_destinatario=str(cof.get("age_destinatario", "")),
        pasta_padrao=_caminho(maq.get("pasta_padrao", "~"), home),
        servicos=list(maq.get("servicos", [])),
        discos=list(maq.get("discos", ["/"])),
        caminhos_bloqueados=[_caminho(p, home) for p in maq.get("caminhos_bloqueados", [])],
        areas_raiz=_caminho(are.get("raiz", "areas"), home),
        backups=_caminho(are.get("backups", "backups"), home),
        repos={nome: _caminho(p, home) for nome, p in are.get("repos", {}).items()},
        memoria_pasta=_caminho(mem.get("pasta", "~/.claude/projects"), home),
        amostras=_caminho(la.get("amostras", "amostras.jsonl"), home),
        lastro_alvo_pct=float(la.get("alvo_pct", 25)),
        lastro_intervalo_s=float(la.get("intervalo_s", 30)),
        lastro_amostra_s=float(la.get("amostra_s", 300)),
        lastro_limite_pct=float(la.get("limite_pct", 20)),
        cloudflare_api=str(cf.get("api", "https://api.cloudflare.com/client/v4")).rstrip("/"),
        cloudflare_segredo=str(cf.get("segredo", "CLOUDFLARE_API_TOKEN")),
        cloudflare_conta=str(cf.get("conta", "")),
        cloudflare_limite_diario=int(cf.get("limite_diario", 100_000)),
        cloudflare_incluido_mensal_paid=int(cf.get("incluido_mensal_paid", 10_000_000)),
        cloudflare_preco_milhao_usd=float(cf.get("preco_milhao_usd", 0.30)),
        terraform_binario=str(tf.get("binario", "terraform")),
        terraform_projetos={nome: _caminho(p, home) for nome, p in tf.get("projetos", {}).items()},
        terraform_segredos=list(tf.get("segredos", ["CLOUDFLARE_API_TOKEN"])),
        terraform_prefixos_gratis=list(tf.get("prefixos_gratis", PREFIXOS_GRATIS)),
        google_segredo=str(go.get("segredo", "GOOGLE_SA_JSON")),
        meta_segredo=str(me.get("segredo", "META_TOKEN")),
        meta_versao=str(me.get("versao", "v23.0")),
        meta_pagina=str(me.get("pagina", "")),
        meta_instagram=str(me.get("instagram", "")),
        meta_catalogo=str(me.get("catalogo", "")),
        navegador_executavel=str(na.get("executavel", "")),
        navegador_sessoes=_caminho(na.get("sessoes", "navegador"), home),
        capturas=_caminho(na.get("capturas", "capturas"), home),
        twilio_sid_segredo=str(te.get("sid_segredo", "TWILIO_ACCOUNT_SID")),
        twilio_token_segredo=str(te.get("token_segredo", "TWILIO_AUTH_TOKEN")),
        telefonia_permitir_gasto=bool(te.get("permitir_gasto", False)),
        telefonia_teto_mensal_usd=float(te.get("teto_mensal_usd", 0)),
        lojas={nome: dict(v) for nome, v in bruto.get("lojas", {}).items()},
        snapshots=_caminho(est.get("snapshots", "snapshots"), home),
        ticketmaster_segredo=str(ev.get("segredo", "TICKETMASTER_KEY")),
        quadro=_caminho(qu.get("banco", "quadro.db"), home),
        quadro_colunas=list(qu.get("colunas", ["a_fazer", "fazendo", "feito"])),
        ollama_url=str(ol.get("url", "http://127.0.0.1:11434")).rstrip("/"),
        ollama_banco=_caminho(ol.get("banco", "ollama.db"), home),
        ollama_tempo_s=float(ol.get("tempo_s", 1800)),
        ollama_max_simultaneas=int(ol.get("max_simultaneas", 2)),
        github_api=str(gh.get("api", "https://api.github.com")).rstrip("/"),
        github_segredo=str(gh.get("segredo", "GITHUB_TOKEN")),
        github_repo_padrao=str(gh.get("repo_padrao", "")),
    )
