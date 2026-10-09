import stat

import pytest

from mcpires.acesso import ErroToken, Tokens


def test_criar_conferir_revogar(tmp_path):
    t = Tokens(tmp_path / "tokens.json")
    a = t.criar("celular")
    b = t.criar("claude-ai")
    assert a != b and len(a) >= 40
    assert t.conferir(a) == "celular"
    assert t.conferir(b) == "claude-ai"
    assert t.conferir("errado") is None
    assert t.conferir("") is None and t.conferir(None) is None
    t.revogar("celular")
    assert t.conferir(a) is None
    assert t.nomes() == ["claude-ai"]


def test_arquivo_nao_guarda_o_token_e_e_0600(tmp_path):
    arq = tmp_path / "tokens.json"
    token = Tokens(arq).criar("pc")
    assert token not in arq.read_text()
    assert stat.S_IMODE(arq.stat().st_mode) == 0o600


def test_nomes_invalidos_e_duplicados(tmp_path):
    t = Tokens(tmp_path / "t.json")
    with pytest.raises(ErroToken):
        t.criar("Com Espaço")
    t.criar("pc")
    with pytest.raises(ErroToken):
        t.criar("pc")
    with pytest.raises(ErroToken):
        t.revogar("nao-existe")
