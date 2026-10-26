from pathlib import Path

from mcpires.config import carregar


def test_padroes_ficam_dentro_do_home(tmp_path):
    cfg = carregar({"MCPIRES_HOME": str(tmp_path)})
    assert cfg.tokens == tmp_path / "tokens.json"
    assert cfg.trava == tmp_path / "DESLIGADO"
    assert cfg.cofre_pasta == tmp_path / "cofre"
    assert cfg.porta == 8765 and cfg.host == "127.0.0.1"
    assert cfg.dominio == ""


def test_arquivo_toml_e_env_sobrepoe(tmp_path):
    (tmp_path / "config.toml").write_text(
        '[servidor]\nporta = 9000\ndominio = "mcp.exemplo.dev"\n'
        '[areas.repos]\nloja = "/srv/loja"\n'
        '[github]\nrepo_padrao = "eu/repo"\n'
    )
    cfg = carregar({
        "MCPIRES_HOME": str(tmp_path),
        "MCPIRES__SERVIDOR__PORTA": "9100",
        "MCPIRES__MAQUINA__SERVICOS": '["caddy", "mcpires"]',
        "OUTRA": "x",
    })
    assert cfg.porta == 9100
    assert cfg.dominio == "mcp.exemplo.dev"
    assert cfg.repos == {"loja": Path("/srv/loja")}
    assert cfg.servicos == ["caddy", "mcpires"]
    assert cfg.github_repo_padrao == "eu/repo"
    assert "mcp.exemplo.dev" in cfg.hosts_permitidos


def test_config_em_outro_lugar(tmp_path):
    arq = tmp_path / "outro.toml"
    arq.write_text('[cofre]\ntipo = "sops"\narquivo_sops = "/etc/x.json"\n')
    cfg = carregar({"MCPIRES_HOME": str(tmp_path / "h"), "MCPIRES_CONFIG": str(arq)})
    assert cfg.cofre_tipo == "sops"
    assert cfg.cofre_arquivo_sops == Path("/etc/x.json")


def test_bloqueados_inclui_cofre_e_tokens(tmp_path):
    cfg = carregar({"MCPIRES_HOME": str(tmp_path)})
    b = cfg.bloqueados()
    assert cfg.cofre_pasta.resolve() in b and cfg.tokens.resolve() in b


def test_config_exemplo_carrega(tmp_path):
    exemplo = Path(__file__).parent.parent / "config.exemplo.toml"
    cfg = carregar({"MCPIRES_HOME": str(tmp_path), "MCPIRES_CONFIG": str(exemplo)})
    assert cfg.porta == 8765 and cfg.telefonia_permitir_gasto is False
    assert cfg.navegador_sessoes.resolve() in cfg.bloqueados()
    assert cfg.quadro_colunas == ["a_fazer", "fazendo", "feito"] and cfg.lastro_alvo_pct == 25
