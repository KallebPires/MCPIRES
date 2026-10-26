import json
from datetime import datetime, timedelta, timezone

import pytest

from mcpires.ferramentas.ociosidade import avaliar, p95
from mcpires.lastro import MB, Amostrador, Lastro
from tests.conftest import chamar

pytestmark = pytest.mark.anyio


class Memoria:
    """Máquina falsa de 100 MB: uso = uso real + o que o lastro segura."""

    def __init__(self, real_mb: int):
        self.real = real_mb * MB
        self.lastro: Lastro | None = None

    def __call__(self):
        segurado = self.lastro.bytes if self.lastro else 0
        return 100 * MB, 100 * MB - self.real - segurado


def lastro_com(real_mb, **kw):
    mem = Memoria(real_mb)
    l = Lastro(bloco=1 * MB, ler_mem=mem, **kw)
    mem.lastro = l
    return l, mem


def test_completa_ate_o_alvo():
    l, _ = lastro_com(5, alvo_pct=25)
    e = l.ajustar()
    assert l.bytes == 20 * MB and e["uso_pct"] == 25.0
    assert all(b[0] == 1 and b[4096] == 1 for b in l.blocos)  # páginas tocadas
    l.ajustar()
    assert l.bytes == 20 * MB  # estável: não cresce na segunda volta


def test_encolhe_quando_o_uso_real_sobe_e_zera_acima_do_alvo():
    l, mem = lastro_com(5)
    l.ajustar()
    mem.real = 15 * MB
    l.ajustar()
    assert l.bytes == 10 * MB
    mem.real = 60 * MB
    l.ajustar()
    assert l.bytes == 0


def test_valida_alvo_e_libera():
    with pytest.raises(ValueError):
        Lastro(alvo_pct=60)
    l, _ = lastro_com(0, alvo_pct=30)
    l.ajustar()
    assert l.bytes == 30 * MB
    l.liberar()
    assert l.bytes == 0


def test_amostrador_grava_media_e_poda(tmp_path):
    relogio = [datetime(2026, 10, 1, tzinfo=timezone.utc)]
    cpu = iter([(1000, 900), (2000, 1400)])  # 500 de 1000 ocioso -> 50%
    rede = iter([0, 3000])
    arq = tmp_path / "amostras.jsonl"
    arq.write_text(json.dumps({"data": "2026-09-01T00:00:00+00:00", "cpu_pct": 1, "mem_pct": 1}) + "\n")
    a = Amostrador(arq, ler_cpu=lambda: next(cpu), ler_rede=lambda: next(rede),
                   ler_mem=lambda: (100, 70), agora=lambda: relogio[0])
    assert a.amostrar() is None  # primeira só guarda referência
    relogio[0] += timedelta(seconds=300)
    s = a.amostrar(lastro_bytes=123)
    assert s["cpu_pct"] == 50.0 and s["mem_pct"] == 30.0 and s["rede_bps"] == 10 and s["lastro_bytes"] == 123
    linhas = arq.read_text().splitlines()
    assert len(linhas) == 1 and "2026-09-01" not in linhas[0]  # a de 30 dias atrás foi podada


def amostras(agora, n, cpu, mem, passo=timedelta(minutes=5)):
    return [{"data": (agora - i * passo).isoformat(), "cpu_pct": cpu, "mem_pct": mem, "rede_bps": 0}
            for i in range(n)]


def test_avaliar_status():
    agora = datetime(2026, 10, 26, tzinfo=timezone.utc)
    assert avaliar([], agora, 20, 300)["status"] == "sem_dados"
    assert avaliar(amostras(agora, 100, 2, 26), agora, 20, 300)["status"] == "ok"
    r = avaliar(amostras(agora, 100, 2, 8), agora, 20, 300)
    assert r["status"] == "risco" and r["mem_p95_pct"] == 8
    assert avaliar(amostras(agora, 100, 30, 8), agora, 20, 300)["status"] == "ok"  # CPU sozinha salva
    velhas = amostras(agora - timedelta(hours=2), 10, 2, 26)
    assert avaliar(velhas, agora, 20, 300)["status"] == "parado"
    assert avaliar(amostras(agora - timedelta(days=8), 10, 2, 26), agora, 20, 300)["status"] == "sem_dados"


def test_p95():
    assert p95(list(range(1, 101))) == 95
    assert p95([7]) == 7 and p95([]) == 0.0


async def test_ferramenta_ociosidade(montar, cfg):
    agora = datetime.now(timezone.utc)
    cfg.amostras.parent.mkdir(parents=True, exist_ok=True)
    cfg.amostras.write_text("".join(json.dumps(a) + "\n" for a in amostras(agora, 20, 3, 27)) + "lixo\n")
    r = await chamar(montar(), "ociosidade")
    assert r.dados["status"] == "ok" and r.dados["amostras"] == 20 and r.dados["limite_pct"] == 20
