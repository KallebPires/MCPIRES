"""Terraform: plan sempre, apply só do plano salvo e só com confirmar=True.

Projetos ficam numa lista na config ([terraform.projetos]); nada de rodar em
pasta qualquer. O apply usa exatamente o arquivo de plano que foi mostrado
(se o estado mudou nesse meio tempo, o próprio Terraform recusa).

Custo zero: o plano é lido em JSON e o apply é recusado se criar/alterar
recurso de tipo fora da lista grátis (prefixos permitidos) ou de tipo
sabidamente pago, mesmo com confirmar=True. Destruir é sempre permitido.
Inversa: terraform_plan(destruir=True) + terraform_apply.
"""

from __future__ import annotations

import hashlib
import json
import shlex
import time
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from ..cofre import ErroCofre
from ..comum import Erro, Recursos
from .maquina import rodar

TEMPO = 600
VALIDADE_PLANO_S = 3600
LIMITE_SAIDA = 20_000
# tipos que custam dinheiro mesmo começando com um prefixo permitido
TIPOS_PAGOS = {
    "cloudflare_load_balancer", "cloudflare_load_balancer_pool", "cloudflare_load_balancer_monitor",
    "cloudflare_argo", "cloudflare_argo_smart_routing", "cloudflare_registrar_domain",
    "cloudflare_spectrum_application", "cloudflare_waiting_room", "cloudflare_waiting_room_event",
    "cloudflare_zone_subscription", "cloudflare_account_subscription", "cloudflare_r2_bucket",
    "cloudflare_stream", "cloudflare_stream_live_input", "cloudflare_logpush_job",
    "cloudflare_workers_for_platforms_dispatch_namespace", "cloudflare_image",
}


def analisar_plano(plano_json: dict, prefixos_permitidos: list[str]) -> dict[str, Any]:
    mudancas, bloqueios = [], []
    for rc in plano_json.get("resource_changes", []):
        acoes = rc.get("change", {}).get("actions", [])
        if acoes in (["no-op"], ["read"]):
            continue
        tipo = rc.get("type", "")
        mudancas.append({"endereco": rc.get("address"), "tipo": tipo, "acoes": acoes})
        if acoes == ["delete"]:
            continue  # apagar nunca custa
        if tipo in TIPOS_PAGOS:
            bloqueios.append(f"{rc.get('address')}: tipo pago ({tipo})")
        elif not any(tipo.startswith(p) for p in prefixos_permitidos):
            bloqueios.append(f"{rc.get('address')}: tipo fora da lista grátis ({tipo})")
        depois = rc.get("change", {}).get("after") or {}
        plano_zona = depois.get("plan") if tipo == "cloudflare_zone" else None
        if plano_zona and plano_zona != "free":
            bloqueios.append(f"{rc.get('address')}: zona em plano pago ({plano_zona})")
    resumo = {a: sum(1 for m in mudancas if a in m["acoes"]) for a in ("create", "update", "delete")}
    return {"mudancas": mudancas, "resumo": resumo, "bloqueios": bloqueios}


def registrar(srv: MCPServer, rec: Recursos) -> None:
    cfg = rec.cfg

    def _projeto(nome: str) -> Path:
        if nome not in cfg.terraform_projetos:
            conhecidos = ", ".join(sorted(cfg.terraform_projetos)) or "nenhum (configure [terraform.projetos])"
            raise Erro(f"projeto desconhecido: {nome}. Conhecidos: {conhecidos}")
        pasta = cfg.terraform_projetos[nome]
        if not pasta.is_dir():
            raise Erro(f"pasta do projeto não existe: {pasta}")
        return pasta

    def _arquivos(nome: str) -> tuple[Path, Path]:
        base = cfg.home / "terraform"
        base.mkdir(parents=True, exist_ok=True)
        return base / f"{nome}.tfplan", base / f"{nome}.json"

    async def _tf(pasta: Path, *args: str) -> dict:
        try:
            env = rec.cofre.ambiente(cfg.terraform_segredos)
        except ErroCofre as e:
            raise Erro(str(e)) from None
        env |= {"TF_IN_AUTOMATION": "1", "TF_INPUT": "0", "CHECKPOINT_DISABLE": "1"}
        r = await rodar(shlex.join([cfg.terraform_binario, *args]), pasta, TEMPO, env, limite=LIMITE_SAIDA)
        r["saida"] = rec.cofre.mascarar(r["saida"])
        return r

    async def _exigir(pasta: Path, *args: str) -> dict:
        r = await _tf(pasta, *args)
        if r["codigo"] != 0:
            raise Erro(f"terraform {args[0]} falhou (código {r['codigo']}):\n{r['saida'][-4000:]}")
        return r

    @srv.tool()
    async def terraform_plan(projeto: str, destruir: bool = False) -> dict[str, Any]:
        """Roda init + plan de um projeto da config e guarda o plano para o apply.

        destruir=True planeja apagar tudo do projeto (a inversa do apply).
        Mostra as mudanças e se algo bloquearia o apply pela regra de custo zero.
        """
        pasta = _projeto(projeto)
        arq_plano, arq_meta = _arquivos(projeto)
        await _exigir(pasta, "init", "-input=false", "-no-color")
        args = ["plan", "-input=false", "-no-color", f"-out={arq_plano}"] + (["-destroy"] if destruir else [])
        r = await _exigir(pasta, *args)
        mostrado = await _exigir(pasta, "show", "-json", str(arq_plano))
        analise = analisar_plano(json.loads(mostrado["saida"]), cfg.terraform_prefixos_gratis)
        meta = {"criado": time.time(), "sha256": hashlib.sha256(arq_plano.read_bytes()).hexdigest(),
                "destruir": destruir, **analise}
        arq_meta.write_text(json.dumps(meta), encoding="utf-8")
        return {"projeto": projeto, "destruir": destruir, **analise,
                "apply_permitido": not analise["bloqueios"],
                "saida": r["saida"][-LIMITE_SAIDA:],
                "proximo_passo": "terraform_apply(projeto, confirmar=True) aplica exatamente este plano"}

    @srv.tool()
    async def terraform_apply(projeto: str, confirmar: bool = False) -> dict[str, Any]:
        """Aplica o último plano salvo do projeto (feito há menos de 1 h). Exige confirmar=True.

        Recusado se o plano tiver recurso pago ou fora da lista grátis.
        """
        pasta = _projeto(projeto)
        arq_plano, arq_meta = _arquivos(projeto)
        if not arq_plano.exists() or not arq_meta.exists():
            raise Erro("nenhum plano salvo: rode terraform_plan antes")
        meta = json.loads(arq_meta.read_text(encoding="utf-8"))
        if time.time() - meta["criado"] > VALIDADE_PLANO_S:
            raise Erro("plano com mais de 1 h: rode terraform_plan de novo")
        if hashlib.sha256(arq_plano.read_bytes()).hexdigest() != meta["sha256"]:
            raise Erro("o arquivo de plano mudou desde o terraform_plan: rode de novo")
        if meta["bloqueios"]:
            raise Erro("apply recusado pela regra de custo zero: " + "; ".join(meta["bloqueios"]))
        if not confirmar:
            return {"executado": False, "faria": f"aplicar o plano de {projeto}", "resumo": meta["resumo"],
                    "mudancas": meta["mudancas"], "destruir": meta["destruir"],
                    "como_executar": "chame de novo com confirmar=True"}
        r = await _exigir(pasta, "apply", "-input=false", "-no-color", str(arq_plano))
        arq_plano.unlink(missing_ok=True)
        arq_meta.unlink(missing_ok=True)
        return {"executado": True, "projeto": projeto, "resumo": meta["resumo"], "saida": r["saida"][-LIMITE_SAIDA:]}
