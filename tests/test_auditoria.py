import json

from mcpires.auditoria import Auditoria, resumir


def test_resumo_omite_segredos_e_conteudo():
    r = resumir({
        "comando": "ls",
        "token": "abc",
        "api_key": "x",
        "conteudo": "linha\n" * 100,
        "longo": "a" * 500,
        "lista": list(range(30)),
    })
    assert r["comando"] == "ls"
    assert r["token"] == "[omitido]" and r["api_key"] == "[omitido]"
    assert r["conteudo"] == "[600 bytes]"
    assert len(r["longo"]) < 260 and r["longo"].endswith("(+300)")
    assert len(r["lista"]) == 21


def test_registrar_jsonl_mascarado(tmp_path):
    arq = tmp_path / "a" / "auditoria.jsonl"
    aud = Auditoria(arq, mascarar=lambda t: t.replace("SEGREDO123", "***"))
    aud.registrar(ferramenta="executar", token="pc", duracao_ms=12.345, ok=True,
                  argumentos={"comando": "echo SEGREDO123"})
    aud.registrar(ferramenta="ler_arquivo", token="pc", duracao_ms=1, ok=False,
                  argumentos={"caminho": "/x"}, erro="não existe")
    linhas = [json.loads(l) for l in arq.read_text().splitlines()]
    assert linhas[0]["ferramenta"] == "executar" and linhas[0]["token"] == "pc"
    assert linhas[0]["argumentos"]["comando"] == "echo ***"
    assert linhas[0]["duracao_ms"] == 12.3 and linhas[0]["ok"] is True
    assert linhas[1]["ok"] is False and linhas[1]["erro"] == "não existe"
    assert "data" in linhas[1]
