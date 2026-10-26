import json
import os
import sys
import textwrap
import time

import pytest

from mcpires.ferramentas.terraform import analisar_plano
from tests.conftest import chamar

pytestmark = pytest.mark.anyio

PREFIXOS = ["cloudflare_", "random_"]

FAKE_TF = textwrap.dedent('''\
    #!{py}
    import os, sys, json
    log = open(os.environ["FAKE_TF_LOG"], "a")
    log.write(json.dumps({{"args": sys.argv[1:], "tem_token": bool(os.environ.get("CLOUDFLARE_API_TOKEN"))}}) + "\\n")
    cmd = sys.argv[1]
    if cmd == "init":
        print("Terraform has been successfully initialized!")
    elif cmd == "plan":
        destino = [a for a in sys.argv if a.startswith("-out=")][0][5:]
        open(destino, "w").write(open(os.environ["FAKE_TF_PLAN"]).read())
        print("Plan: 1 to add. token=" + os.environ.get("CLOUDFLARE_API_TOKEN", ""))
    elif cmd == "show":
        print(open(sys.argv[-1]).read())
    elif cmd == "apply":
        print("Apply complete! Resources: 1 added.")
    sys.exit(int(os.environ.get("FAKE_TF_CODIGO_" + cmd, "0")))
''')


def mudanca(tipo, acoes, depois=None, nome="x"):
    return {"address": f"{tipo}.{nome}", "type": tipo, "change": {"actions": acoes, "after": depois or {}}}


def test_analisar_plano():
    p = {"resource_changes": [
        mudanca("cloudflare_dns_record", ["create"]),
        mudanca("cloudflare_dns_record", ["no-op"], nome="y"),
        mudanca("cloudflare_load_balancer", ["create"]),
        mudanca("google_compute_instance", ["create"]),
        mudanca("aws_instance", ["delete"]),
        mudanca("cloudflare_zone", ["update"], {"plan": "pro"}),
        mudanca("random_id", ["delete", "create"]),
    ]}
    a = analisar_plano(p, PREFIXOS)
    assert a["resumo"] == {"create": 4, "update": 1, "delete": 2}
    assert len(a["bloqueios"]) == 3
    assert any("load_balancer" in b for b in a["bloqueios"])
    assert any("google_compute_instance" in b for b in a["bloqueios"])
    assert any("plano pago" in b for b in a["bloqueios"])
    assert not any("aws_instance" in b for b in a["bloqueios"])  # apagar nunca custa


@pytest.fixture
def tf(tmp_path, cfg, cofre, monkeypatch):
    cofre.gravar("CLOUDFLARE_API_TOKEN", "cf-token-super-secreto")
    binario = tmp_path / "terraform"
    binario.write_text(FAKE_TF.format(py=sys.executable))
    binario.chmod(0o755)
    projeto = tmp_path / "infra"
    projeto.mkdir()
    cfg.terraform_binario = str(binario)
    cfg.terraform_projetos = {"dns": projeto}
    plano = tmp_path / "plano.json"
    log = tmp_path / "tf.log"
    monkeypatch.setenv("FAKE_TF_PLAN", str(plano))
    monkeypatch.setenv("FAKE_TF_LOG", str(log))

    def definir(*mudancas):
        plano.write_text(json.dumps({"resource_changes": list(mudancas)}))

    definir(mudanca("cloudflare_dns_record", ["create"]))

    def chamadas():
        return [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []

    return definir, chamadas


async def test_plan_e_apply_com_confirmar(montar, tf):
    _, chamadas = tf
    srv = montar()
    r = await chamar(srv, "terraform_plan", projeto="dns")
    assert not r.erro, r.texto
    assert r.dados["resumo"]["create"] == 1 and r.dados["apply_permitido"] is True
    assert "cf-token-super-secreto" not in r.texto and "***" in r.dados["saida"]
    assert [c["args"][0] for c in chamadas()] == ["init", "plan", "show"]
    assert all(c["tem_token"] for c in chamadas())

    r = await chamar(srv, "terraform_apply", projeto="dns")
    assert r.dados["executado"] is False and "apply" not in [c["args"][0] for c in chamadas()]

    r = await chamar(srv, "terraform_apply", projeto="dns", confirmar=True)
    assert r.dados["executado"] is True
    apply = [c for c in chamadas() if c["args"][0] == "apply"][0]
    assert apply["args"][-1].endswith("dns.tfplan")  # aplica o plano salvo, não um plano novo
    # plano consumido: outro apply exige outro plan
    assert (await chamar(srv, "terraform_apply", projeto="dns", confirmar=True)).erro


async def test_apply_recusa_recurso_pago(montar, tf):
    definir, chamadas = tf
    definir(mudanca("cloudflare_dns_record", ["create"]), mudanca("google_compute_instance", ["create"]))
    srv = montar()
    r = await chamar(srv, "terraform_plan", projeto="dns")
    assert r.dados["apply_permitido"] is False
    r = await chamar(srv, "terraform_apply", projeto="dns", confirmar=True)
    assert r.erro and "custo zero" in r.texto
    assert "apply" not in [c["args"][0] for c in chamadas()]


async def test_destruir_e_a_inversa(montar, tf):
    definir, chamadas = tf
    definir(mudanca("google_compute_instance", ["delete"]))
    srv = montar()
    r = await chamar(srv, "terraform_plan", projeto="dns", destruir=True)
    assert r.dados["apply_permitido"] is True and r.dados["destruir"] is True
    assert "-destroy" in [c for c in chamadas() if c["args"][0] == "plan"][0]["args"]
    assert (await chamar(srv, "terraform_apply", projeto="dns", confirmar=True)).dados["executado"]


async def test_plano_velho_ou_alterado(montar, tf, cfg):
    srv = montar()
    await chamar(srv, "terraform_plan", projeto="dns")
    meta = cfg.home / "terraform" / "dns.json"
    dados = json.loads(meta.read_text())
    dados["criado"] = time.time() - 7200
    meta.write_text(json.dumps(dados))
    r = await chamar(srv, "terraform_apply", projeto="dns", confirmar=True)
    assert r.erro and "1 h" in r.texto
    await chamar(srv, "terraform_plan", projeto="dns")
    (cfg.home / "terraform" / "dns.tfplan").write_text("adulterado")
    r = await chamar(srv, "terraform_apply", projeto="dns", confirmar=True)
    assert r.erro and "mudou" in r.texto


async def test_erros(montar, tf, monkeypatch):
    srv = montar()
    assert (await chamar(srv, "terraform_plan", projeto="outro")).erro
    assert (await chamar(srv, "terraform_apply", projeto="dns")).erro  # sem plano salvo
    monkeypatch.setenv("FAKE_TF_CODIGO_plan", "1")
    r = await chamar(srv, "terraform_plan", projeto="dns")
    assert r.erro and "terraform plan falhou" in r.texto and "cf-token-super-secreto" not in r.texto
