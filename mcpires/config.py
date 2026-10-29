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
    # github
    github_api: str = "https://api.github.com"
    github_segredo: str = "GITHUB_TOKEN"
    github_repo_padrao: str = ""
    # fábrica de sites (pasta fabrica/ deste repositório, para a ferramenta "fabrica")
    fabrica_pasta: Path | None = None
    # cloudflare
    cloudflare_api: str = "https://api.cloudflare.com/client/v4"
    cloudflare_segredo: str = "CLOUDFLARE_API_TOKEN"
    cloudflare_conta: str = ""
    # google (search console): JSON da conta de serviço guardado no cofre
    google_segredo: str = "GOOGLE_SERVICE_ACCOUNT_JSON"
    # meta (instagram/facebook graph api)
    meta_api: str = "https://graph.facebook.com"
    meta_versao: str = "v23.0"
    meta_segredo: str = "META_ACCESS_TOKEN"
    meta_ig_usuario: str = ""
    # whatsapp (evolution api v2, self-hosted; apikey no cofre)
    whatsapp_url: str = "http://127.0.0.1:8080"
    whatsapp_segredo: str = "EVOLUTION_API_KEY"
    whatsapp_instancia: str = ""

    @property
    def hosts_permitidos(self) -> list[str]:
        hosts = [f"127.0.0.1:{self.porta}", f"localhost:{self.porta}", "127.0.0.1", "localhost"]
        if self.dominio:
            hosts += [self.dominio, f"{self.dominio}:443"]
        return hosts

    def bloqueados(self) -> list[Path]:
        """Caminhos que nenhuma ferramenta de arquivo pode ler ou escrever."""
        base = [self.cofre_pasta, self.tokens, self.cofre_arquivo_sops]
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
    fab = bruto.get("fabrica", {})
    cf = bruto.get("cloudflare", {})
    goo = bruto.get("google", {})
    me = bruto.get("meta", {})
    wa = bruto.get("whatsapp", {})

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
        github_api=str(gh.get("api", "https://api.github.com")).rstrip("/"),
        github_segredo=str(gh.get("segredo", "GITHUB_TOKEN")),
        github_repo_padrao=str(gh.get("repo_padrao", "")),
        fabrica_pasta=_caminho(fab["pasta"], home) if fab.get("pasta") else None,
        cloudflare_api=str(cf.get("api", "https://api.cloudflare.com/client/v4")).rstrip("/"),
        cloudflare_segredo=str(cf.get("segredo", "CLOUDFLARE_API_TOKEN")),
        cloudflare_conta=str(cf.get("conta", "")),
        google_segredo=str(goo.get("segredo", "GOOGLE_SERVICE_ACCOUNT_JSON")),
        meta_api=str(me.get("api", "https://graph.facebook.com")).rstrip("/"),
        meta_versao=str(me.get("versao", "v23.0")),
        meta_segredo=str(me.get("segredo", "META_ACCESS_TOKEN")),
        meta_ig_usuario=str(me.get("ig_usuario", "")),
        whatsapp_url=str(wa.get("url", "http://127.0.0.1:8080")).rstrip("/"),
        whatsapp_segredo=str(wa.get("segredo", "EVOLUTION_API_KEY")),
        whatsapp_instancia=str(wa.get("instancia", "")),
    )
