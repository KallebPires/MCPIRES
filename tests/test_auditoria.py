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


def test_segredo_com_aspas_ou_cortado_no_resumo_nao_vaza(tmp_path):
    # mascarar o JSON pronto falhava: json.dumps escapa aspas/quebra de linha
    # e o resumo corta em 200 caracteres, sobrando o começo do segredo
    com_aspas = 'abc"def\nghi'
    longo = "L" * 190 + "Z" * 50
    segredos = [com_aspas, longo]

    def mascarar(t):
        for s in segredos:
            t = t.replace(s, "***")
        return t

    arq = tmp_path / "auditoria.jsonl"
    Auditoria(arq, mascarar=mascarar).registrar(
        ferramenta="executar", token="pc", duracao_ms=1, ok=False,
        argumentos={"comando": f"echo {com_aspas}", "outro": "x" * 5 + longo},
        erro=f"falhou com {com_aspas}")
    texto = arq.read_text()
    linha = json.loads(texto)
    assert "def" not in linha["argumentos"]["comando"]
    assert "LLLLLLLLLL" not in linha["argumentos"]["outro"]
    assert "def" not in linha["erro"]
