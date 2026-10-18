import io

import pytest

from mcpires.acesso import Tokens
from mcpires.cli import main
from mcpires.config import carregar


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("MCPIRES_HOME", str(tmp_path))
    return tmp_path


def test_token_criado_aparece_uma_vez(home, capsys):
    assert main(["token", "criar", "celular"]) == 0
    saida = capsys.readouterr().out
    token = [l.strip() for l in saida.splitlines() if l.startswith("  ")][0]
    assert Tokens(home / "tokens.json").conferir(token) == "celular"
    main(["token", "listar"])
    listagem = capsys.readouterr().out
    assert "celular" in listagem and token not in listagem
    assert main(["token", "revogar", "celular"]) == 0
    assert main(["token", "revogar", "celular"]) == 1


def test_segredos_nunca_impressos(home, capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("valor-secreto-cli\n"))
    assert main(["segredo", "gravar", "MEU_TOKEN"]) == 0
    monkeypatch.setattr("sys.stdin", io.StringIO("outro-valor-cli\n"))
    with pytest.raises(SystemExit):
        main(["segredo", "gravar", "MEU_TOKEN"])  # já existe: usar trocar
    assert main(["segredo", "trocar", "MEU_TOKEN"]) == 0
    main(["segredo", "listar"])
    saida = capsys.readouterr().out
    assert "MEU_TOKEN" in saida and "valor-secreto-cli" not in saida and "outro-valor-cli" not in saida
    assert (home / "cofre" / "MEU_TOKEN").read_text() == "outro-valor-cli"
    assert main(["segredo", "remover", "MEU_TOKEN"]) == 0
    assert main(["segredo", "remover", "MEU_TOKEN"]) == 1


def test_desligar_e_ligar(home, capsys):
    cfg = carregar()
    main(["desligar"])
    assert cfg.trava.exists()
    main(["estado"])
    assert "DESLIGADO" in capsys.readouterr().out
    main(["ligar"])
    assert not cfg.trava.exists()
