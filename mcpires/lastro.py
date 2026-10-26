"""Lastro: mantém a máquina acima da linha de ociosidade da Oracle Always Free.

A Oracle recolhe instância grátis quando, em 7 dias, CPU (p95), rede e memória
ficam TODAS abaixo de 20% (memória só conta nas máquinas A1/ARM). Basta uma
das três passar da linha. A mais barata é a memória: não gasta CPU nem rede.

O lastro segura só a memória que falta para o uso total chegar ao alvo
(padrão 25%). Quando o uso real sobe (Ollama, builds), ele encolhe sozinho;
quando o uso real passa do alvo, ele fica zerado.
O processo roda com OOMScoreAdjust=1000: se faltar memória, o kernel mata
ele primeiro.

Também grava uma amostra (CPU, memória, rede) a cada `amostra_s` em JSONL,
que a ferramenta `ociosidade` lê para mostrar o p95 dos últimos 7 dias.
"""

from __future__ import annotations

import json
import signal
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from .config import Config
from .ferramentas import maquina

MB = 1024 * 1024
PAGINA = 4096
RETENCAO = timedelta(days=8)


def ler_memoria() -> tuple[int, int]:
    """(total, disponível) em bytes."""
    info = maquina.memoria()
    return info["total"], info["disponivel"]


def ler_rede() -> int:
    """Bytes recebidos + enviados desde o boot, sem a interface lo."""
    total = 0
    for linha in (maquina.PROC / "net" / "dev").read_text().splitlines()[2:]:
        nome, _, dados = linha.partition(":")
        if nome.strip() == "lo":
            continue
        campos = dados.split()
        total += int(campos[0]) + int(campos[8])
    return total


def _bloco_residente(tamanho: int) -> bytearray:
    """bytearray com todas as páginas tocadas (senão o kernel não aloca de verdade)."""
    bloco = bytearray(tamanho)
    bloco[::PAGINA] = b"\x01" * len(range(0, tamanho, PAGINA))
    return bloco


class Lastro:
    def __init__(self, alvo_pct: float = 25.0, bloco: int = 64 * MB,
                 ler_mem: Callable[[], tuple[int, int]] = ler_memoria):
        if not 0 <= alvo_pct <= 50:
            raise ValueError("alvo_pct precisa ficar entre 0 e 50")
        self.alvo_pct = alvo_pct
        self.bloco = bloco
        self.ler_mem = ler_mem
        self.blocos: list[bytearray] = []

    @property
    def bytes(self) -> int:
        return len(self.blocos) * self.bloco

    def ajustar(self) -> dict:
        total, disponivel = self.ler_mem()
        real = max(0, (total - disponivel) - self.bytes)  # uso sem contar o lastro
        desejado = max(0.0, total * self.alvo_pct / 100 - real)
        quantos = int(desejado // self.bloco)
        while len(self.blocos) < quantos:
            self.blocos.append(_bloco_residente(self.bloco))
        del self.blocos[quantos:]
        return {"total": total, "uso_real": real, "lastro": self.bytes,
                "uso_pct": round(100 * (real + self.bytes) / total, 1) if total else 0.0}

    def liberar(self) -> None:
        self.blocos.clear()


class Amostrador:
    """Grava CPU, memória e rede em JSONL; apaga o que passou de 8 dias."""

    def __init__(self, arquivo: Path, ler_cpu=maquina._ler_cpu, ler_rede=ler_rede, ler_mem=ler_memoria,
                 agora=lambda: datetime.now(timezone.utc)):
        self.arquivo = arquivo
        self._ler_cpu, self._ler_rede, self._ler_mem, self._agora = ler_cpu, ler_rede, ler_mem, agora
        self._anterior: tuple[float, int, int, int] | None = None
        self._ultima_poda: datetime | None = None

    def amostrar(self, lastro_bytes: int = 0) -> dict | None:
        """A primeira chamada só guarda a referência; as próximas gravam a média do intervalo."""
        agora = self._agora()
        cpu_total, cpu_ocioso = self._ler_cpu()
        rede = self._ler_rede()
        instante = agora.timestamp()
        anterior, self._anterior = self._anterior, (instante, cpu_total, cpu_ocioso, rede)
        if anterior is None:
            return None
        t0, tot0, oc0, rede0 = anterior
        dt_cpu = cpu_total - tot0
        total, disponivel = self._ler_mem()
        amostra = {
            "data": agora.isoformat(timespec="seconds"),
            "cpu_pct": round(100 * (1 - (cpu_ocioso - oc0) / dt_cpu), 1) if dt_cpu > 0 else 0.0,
            "mem_pct": round(100 * (total - disponivel) / total, 1) if total else 0.0,
            "rede_bps": round(max(0, rede - rede0) / max(instante - t0, 1e-6)),
            "lastro_bytes": lastro_bytes,
        }
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        with open(self.arquivo, "a", encoding="utf-8") as f:
            f.write(json.dumps(amostra) + "\n")
        if self._ultima_poda is None or agora - self._ultima_poda > timedelta(hours=6):
            self.podar(agora)
            self._ultima_poda = agora
        return amostra

    def podar(self, agora: datetime) -> None:
        if not self.arquivo.exists():
            return
        limite = agora - RETENCAO
        linhas = [l for l in self.arquivo.read_text(encoding="utf-8").splitlines()
                  if l.strip() and _data(l) and _data(l) >= limite]
        tmp = self.arquivo.with_suffix(".tmp")
        tmp.write_text("".join(l + "\n" for l in linhas), encoding="utf-8")
        tmp.replace(self.arquivo)


def _data(linha: str) -> datetime | None:
    try:
        return datetime.fromisoformat(json.loads(linha)["data"])
    except (ValueError, KeyError, TypeError):
        return None


def rodar(cfg: Config) -> None:  # pragma: no cover - laço infinito; as partes têm teste
    lastro = Lastro(cfg.lastro_alvo_pct)
    amostrador = Amostrador(cfg.amostras)
    parar = False

    def _sinal(*_):
        nonlocal parar
        parar = True

    signal.signal(signal.SIGTERM, _sinal)
    signal.signal(signal.SIGINT, _sinal)
    proxima_amostra = 0.0
    while not parar:
        estado = lastro.ajustar()
        if time.monotonic() >= proxima_amostra:
            amostrador.amostrar(estado["lastro"])
            proxima_amostra = time.monotonic() + cfg.lastro_amostra_s
        for _ in range(int(cfg.lastro_intervalo_s * 10)):
            if parar:
                break
            time.sleep(0.1)
    lastro.liberar()
