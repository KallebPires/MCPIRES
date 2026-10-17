import json
import os
import stat
import sys
import textwrap

import pytest

from mcpires.cofre import CofreArquivos, CofreSops, ErroCofre


def test_arquivos_gravar_ler_remover(tmp_path):
    c = CofreArquivos(tmp_path / "cofre")
    assert c.nomes() == []
    c.gravar("GITHUB_TOKEN", "ghp_valor_secreto")
    c.gravar("OUTRO", "outro-valor")
    assert c.nomes() == ["GITHUB_TOKEN", "OUTRO"]
    assert c.obter("GITHUB_TOKEN") == "ghp_valor_secreto"
    assert stat.S_IMODE((tmp_path / "cofre").stat().st_mode) == 0o700
    assert stat.S_IMODE((tmp_path / "cofre" / "OUTRO").stat().st_mode) == 0o600
    c.gravar("OUTRO", "trocado-valor")
    assert c.obter("OUTRO") == "trocado-valor"
    c.remover("OUTRO")
    assert c.nomes() == ["GITHUB_TOKEN"]
    with pytest.raises(ErroCofre):
        c.remover("OUTRO")


def test_nome_invalido_e_valor_vazio(tmp_path):
    c = CofreArquivos(tmp_path)
    for nome in ("minusculo", "../X", "COM-HIFEN", ""):
        with pytest.raises(ErroCofre):
            c.gravar(nome, "valor")
    with pytest.raises(ErroCofre):
        c.gravar("BOM", "")


def test_ambiente_e_mascara(tmp_path):
    c = CofreArquivos(tmp_path)
    c.gravar("A", "valor-do-a-123")
    c.gravar("CURTO", "abc")  # curto demais para mascarar sem estragar texto comum
    assert c.ambiente(["A"]) == {"A": "valor-do-a-123"}
    with pytest.raises(ErroCofre):
        c.ambiente(["NAO_EXISTE"])
    assert c.mascarar("x valor-do-a-123 y abc") == "x *** y abc"


FAKE_SOPS = textwrap.dedent('''\
    #!{py}
    # sops de mentira: "criptografa" invertendo o JSON e registra argv.
    import json, sys
    open({log!r}, "a").write(json.dumps(sys.argv) + "\\n")
    acao = sys.argv[1]
    if acao == "encrypt":
        dados = sys.stdin.read()
        sys.stdout.write(json.dumps({{"sops_fake": dados[::-1]}}))
    elif acao == "decrypt":
        bruto = json.load(open(sys.argv[-1]))
        sys.stdout.write(bruto["sops_fake"][::-1])
''')


@pytest.fixture
def sops_falso(tmp_path):
    log = tmp_path / "argv.log"
    binario = tmp_path / "sops"
    binario.write_text(FAKE_SOPS.format(py=sys.executable, log=str(log)))
    binario.chmod(0o755)
    return str(binario), log


def test_sops_valor_nunca_em_argv(tmp_path, sops_falso):
    binario, log = sops_falso
    arq = tmp_path / "cofre.sops.json"
    c = CofreSops(arq, "age1destinatario", binario=binario)
    assert c.nomes() == []
    c.gravar("TOKEN_X", "valor-super-secreto")
    c.gravar("TOKEN_Y", "outro-super-secreto")
    assert c.nomes() == ["TOKEN_X", "TOKEN_Y"]
    assert c.obter("TOKEN_X") == "valor-super-secreto"
    assert "valor-super-secreto" not in arq.read_text()
    assert stat.S_IMODE(arq.stat().st_mode) == 0o600
    c.remover("TOKEN_X")
    assert c.nomes() == ["TOKEN_Y"]
    assert "super-secreto" not in log.read_text()
    assert any("age1destinatario" in l for l in log.read_text().splitlines())


def test_sops_sem_destinatario_nao_grava(tmp_path, sops_falso):
    c = CofreSops(tmp_path / "c.json", "", binario=sops_falso[0])
    with pytest.raises(ErroCofre):
        c.gravar("X_Y", "valor")
