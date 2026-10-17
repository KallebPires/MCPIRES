"""Máquina: executar comando, arquivos e saúde."""

from __future__ import annotations

import asyncio
import os
import shutil
import signal
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer

from ..cofre import ErroCofre
from ..comum import Erro, Recursos, dentro_de

TEMPO_MAXIMO = 900
LIMITE_SAIDA = 60_000
LIMITE_LEITURA = 256_000
# folga lida além do limite: o corte acontece DEPOIS de mascarar, senão um
# segredo partido na borda do corte escapa do *** (vazava o pedaço final)
MARGEM_MASCARA = 4096
PROC = Path("/proc")


# ---------------------------------------------------------------- executar

def _matar_grupo(pid: int, espera: float = 3.0) -> None:
    try:
        os.killpg(pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    fim = time.monotonic() + espera
    while time.monotonic() < fim:
        try:
            os.killpg(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.05)
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


async def rodar(comando: str, pasta: Path, tempo_limite: float, env_extra: dict[str, str],
                limite: int = LIMITE_SAIDA, mascarar=None) -> dict:
    """Roda `bash -c comando` num grupo de processos próprio.

    No tempo-limite mata o grupo inteiro (TERM, depois KILL). A saída
    (stdout+stderr juntos) é guardada num buffer que mantém só o fim.
    mascarar: aplicado antes do corte final (ver MARGEM_MASCARA).
    """
    inicio = time.monotonic()
    proc = await asyncio.create_subprocess_exec(
        "/bin/bash", "-c", comando,
        cwd=str(pasta), env={**os.environ, **env_extra},
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    buf = bytearray()
    total = 0

    async def ler() -> None:
        nonlocal total
        assert proc.stdout is not None
        while chunk := await proc.stdout.read(65536):
            total += len(chunk)
            buf.extend(chunk)
            if len(buf) > 2 * (limite + MARGEM_MASCARA):
                del buf[:-(limite + MARGEM_MASCARA)]

    leitor = asyncio.create_task(ler())
    esgotado = False
    try:
        await asyncio.wait_for(proc.wait(), tempo_limite)
    except TimeoutError:
        esgotado = True
        await asyncio.to_thread(_matar_grupo, proc.pid)
        await proc.wait()
    # processos em segundo plano podem segurar o pipe: espera pouco e larga
    try:
        await asyncio.wait_for(asyncio.shield(leitor), 1.0)
    except TimeoutError:
        leitor.cancel()

    texto = bytes(buf[-(limite + MARGEM_MASCARA):]).decode("utf-8", errors="replace")
    if mascarar:
        texto = mascarar(texto)
    saida = texto[-limite:]
    return {
        "codigo": proc.returncode,
        "saida": saida,
        "cortado": total > len(saida.encode()),
        "bytes_totais": total,
        "tempo_esgotado": esgotado,
        "duracao_s": round(time.monotonic() - inicio, 3),
    }


# ---------------------------------------------------------------- saúde

def _ler_cpu() -> tuple[int, int]:
    campos = (PROC / "stat").read_text().splitlines()[0].split()[1:]
    valores = [int(v) for v in campos]
    ocioso = valores[3] + (valores[4] if len(valores) > 4 else 0)
    return sum(valores), ocioso


def uso_cpu(intervalo: float = 0.2) -> float:
    t1, o1 = _ler_cpu()
    time.sleep(intervalo)
    t2, o2 = _ler_cpu()
    dt = t2 - t1
    return round(100.0 * (1 - (o2 - o1) / dt), 1) if dt > 0 else 0.0


def memoria() -> dict:
    info = {}
    for linha in (PROC / "meminfo").read_text().splitlines():
        chave, _, resto = linha.partition(":")
        info[chave] = int(resto.split()[0]) * 1024
    total = info.get("MemTotal", 0)
    livre = info.get("MemAvailable", info.get("MemFree", 0))
    return {"total": total, "disponivel": livre, "uso_pct": round(100 * (1 - livre / total), 1) if total else 0,
            "swap_total": info.get("SwapTotal", 0), "swap_livre": info.get("SwapFree", 0)}


def uptime_s() -> float:
    return float((PROC / "uptime").read_text().split()[0])


def carga() -> list[float]:
    return [float(x) for x in (PROC / "loadavg").read_text().split()[:3]]


def estado_servico(nome: str) -> str:
    try:
        r = subprocess.run(["systemctl", "is-active", nome], capture_output=True, text=True, timeout=5)
        return r.stdout.strip() or "desconhecido"
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return "desconhecido"


# ---------------------------------------------------------------- registro

def registrar(srv: MCPServer, rec: Recursos) -> None:
    cfg = rec.cfg

    def _caminho(caminho: str) -> Path:
        p = Path(caminho).expanduser()
        if not p.is_absolute():
            p = cfg.pasta_padrao / p
        if dentro_de(p, cfg.bloqueados()):
            raise Erro("caminho protegido (cofre/tokens): acesso negado")
        return p

    @srv.tool()
    async def executar(comando: str, pasta: str | None = None, tempo_limite: int = 120,
                       segredos: list[str] | None = None) -> dict[str, Any]:
        """Roda um comando de shell (bash -c) na máquina.

        pasta: diretório de trabalho (padrão: maquina.pasta_padrao).
        tempo_limite: segundos, máximo 900; no estouro o grupo de processos inteiro morre.
        segredos: nomes do cofre que viram variáveis de ambiente com o mesmo nome
        (o valor nunca volta: qualquer valor do cofre na saída aparece como ***).
        A saída (stdout+stderr) é cortada em ~60 kB, mantendo o fim.
        """
        if not 1 <= tempo_limite <= TEMPO_MAXIMO:
            raise Erro(f"tempo_limite deve ficar entre 1 e {TEMPO_MAXIMO} s")
        dir_trabalho = Path(pasta).expanduser() if pasta else cfg.pasta_padrao
        if not dir_trabalho.is_absolute():
            dir_trabalho = cfg.pasta_padrao / dir_trabalho
        if not dir_trabalho.is_dir():
            raise Erro(f"pasta inexistente: {dir_trabalho}")
        try:
            env = rec.cofre.ambiente(segredos or [])
        except ErroCofre as e:
            raise Erro(str(e)) from None
        return await rodar(comando, dir_trabalho, tempo_limite, env, mascarar=rec.cofre.mascarador())

    @srv.tool()
    def ler_arquivo(caminho: str, inicio: int = 1, quantidade: int = 400) -> dict[str, Any]:
        """Lê um arquivo de texto. inicio: primeira linha (1 = começo); quantidade: nº de linhas."""
        p = _caminho(caminho)
        if not p.is_file():
            raise Erro(f"arquivo inexistente: {p}")
        if inicio < 1 or quantidade < 1:
            raise Erro("inicio e quantidade devem ser >= 1")
        linhas: list[str] = []
        total = 0
        tamanho = 0
        cortado = False
        with open(p, encoding="utf-8", errors="replace") as f:
            for numero, linha in enumerate(f, start=1):
                total = numero
                if inicio <= numero < inicio + quantidade and not cortado:
                    tamanho += len(linha)
                    if tamanho > LIMITE_LEITURA:
                        cortado = True
                        continue
                    linhas.append(linha.rstrip("\n"))
        return {
            "caminho": str(p),
            "inicio": inicio,
            "linhas": rec.cofre.mascarar("\n".join(linhas)),
            "linhas_devolvidas": len(linhas),
            "total_linhas": total,
            "cortado_por_tamanho": cortado,
        }

    @srv.tool()
    def escrever_arquivo(caminho: str, conteudo: str,
                         modo: Literal["substituir", "acrescentar"] = "substituir",
                         criar_pastas: bool = True) -> dict[str, Any]:
        """Escreve um arquivo de texto (troca atômica no modo substituir). Inversa: apagar_arquivo."""
        p = _caminho(caminho)
        if criar_pastas:
            p.parent.mkdir(parents=True, exist_ok=True)
        elif not p.parent.is_dir():
            raise Erro(f"pasta inexistente: {p.parent}")
        existia = p.exists()
        if modo == "acrescentar":
            with open(p, "a", encoding="utf-8") as f:
                f.write(conteudo)
        else:
            fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=f".{p.name}.")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(conteudo)
                if existia:
                    shutil.copymode(p, tmp)
                os.replace(tmp, p)
            except BaseException:
                Path(tmp).unlink(missing_ok=True)
                raise
        return {"caminho": str(p), "bytes": len(conteudo.encode()), "modo": modo, "criado": not existia}

    @srv.tool()
    def apagar_arquivo(caminho: str) -> dict[str, Any]:
        """Move um arquivo ou pasta para a lixeira do servidor (dá pra recuperar). Inversa de escrever_arquivo."""
        p = _caminho(caminho)
        if not p.exists():
            raise Erro(f"não existe: {p}")
        carimbo = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        destino = cfg.lixeira / carimbo / p.name
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), destino)
        return {"origem": str(p), "na_lixeira": str(destino)}

    @srv.tool()
    def listar_pasta(caminho: str = ".", ocultos: bool = False, limite: int = 500) -> dict[str, Any]:
        """Lista uma pasta: nome, tipo, tamanho e data de modificação."""
        p = _caminho(caminho)
        if not p.is_dir():
            raise Erro(f"pasta inexistente: {p}")
        itens = []
        nomes = sorted(os.listdir(p))
        for nome in nomes:
            if not ocultos and nome.startswith("."):
                continue
            if len(itens) >= limite:
                break
            alvo = p / nome
            try:
                st = alvo.lstat()
            except OSError:
                continue
            tipo = "link" if alvo.is_symlink() else "pasta" if alvo.is_dir() else "arquivo"
            itens.append({
                "nome": nome, "tipo": tipo, "tamanho": st.st_size,
                "modificado": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(timespec="seconds"),
            })
        return {"caminho": str(p), "itens": itens, "total": len(nomes), "cortado": len(itens) >= limite}

    @srv.tool()
    async def saude() -> dict[str, Any]:
        """Saúde da máquina: CPU, carga, memória, discos, uptime e serviços principais."""
        discos = []
        for d in cfg.discos:
            try:
                u = shutil.disk_usage(d)
            except OSError:
                discos.append({"ponto": d, "erro": "inacessível"})
                continue
            discos.append({"ponto": d, "total": u.total, "livre": u.free,
                           "uso_pct": round(100 * u.used / u.total, 1) if u.total else 0})
        servicos = {s: await asyncio.to_thread(estado_servico, s) for s in cfg.servicos}
        return {
            "cpu_pct": await asyncio.to_thread(uso_cpu),
            "nucleos": os.cpu_count(),
            "carga": carga(),
            "memoria": memoria(),
            "discos": discos,
            "uptime_s": uptime_s(),
            "servicos": servicos,
            "tudo_de_pe": all(v == "active" for v in servicos.values()),
        }

    @srv.tool()
    def segredos() -> dict[str, Any]:
        """Lista os NOMES dos segredos do cofre (nunca os valores).

        Para usar um segredo, passe o nome em executar(segredos=[...]): ele vira
        variável de ambiente do comando. Gravar/trocar/remover só pelo CLI local.
        """
        try:
            return {"nomes": rec.cofre.nomes(), "tipo": cfg.cofre_tipo}
        except ErroCofre as e:
            raise Erro(str(e)) from None
