"""CLI local. Só roda na máquina: é aqui que se liga/desliga, cria tokens e mexe no cofre.

  mcpires servir
  mcpires lastro            (mantém a máquina acima da linha de ociosidade da Oracle)
  mcpires desligar | ligar | estado
  mcpires token criar NOME | listar | revogar NOME
  mcpires segredo listar | gravar NOME | trocar NOME | remover NOME

Valores de segredo entram por prompt oculto (ou stdin, se não for terminal) e
nunca são impressos.
"""

from __future__ import annotations

import argparse
import getpass
import logging
import sys

from . import __version__
from .acesso import ErroToken, Tokens
from .cofre import ErroCofre
from .cofre import abrir as abrir_cofre
from .config import carregar


class FiltroSegredos(logging.Filter):
    """Mascara valores do cofre em qualquer linha de log (última barreira)."""

    def __init__(self, cofre):
        super().__init__()
        self.cofre = cofre

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:
            return True
        mascarada = self.cofre.mascarar(msg)
        if mascarada != msg:
            record.msg, record.args = mascarada, None
        return True


def _ler_valor(nome: str) -> str:
    if sys.stdin.isatty():
        valor = getpass.getpass(f"valor de {nome} (não aparece): ")
        if valor != getpass.getpass("repita: "):
            raise SystemExit("os valores não batem")
    else:
        valor = sys.stdin.read().rstrip("\n")
    if not valor:
        raise SystemExit("valor vazio")
    return valor


def cmd_servir(cfg) -> None:
    import uvicorn

    from .servidor import criar_app

    cofre = abrir_cofre(cfg)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    filtro = FiltroSegredos(cofre)
    for h in logging.getLogger().handlers:
        h.addFilter(filtro)
    # o cliente HTTP loga cada URL; algumas APIs (Ticketmaster) põem a chave na URL
    for nome in ("httpx2", "httpcore2"):
        logging.getLogger(nome).setLevel(logging.WARNING)
    app = criar_app(cfg)
    # access_log desligado: o caminho da URL pode conter o token
    uvicorn.run(app, host=cfg.host, port=cfg.porta, access_log=False, log_config=None,
                proxy_headers=True, forwarded_allow_ips="127.0.0.1", server_header=False)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="mcpires", description="servidor MCP pessoal")
    ap.add_argument("--versao", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("servir", help="sobe o servidor HTTP")
    sub.add_parser("lastro", help="segura memória para a Oracle Always Free não recolher a máquina")
    sub.add_parser("desligar", help="cria o arquivo de trava: tudo passa a responder 503")
    sub.add_parser("ligar", help="remove o arquivo de trava")
    sub.add_parser("estado", help="mostra se está ligado e onde ficam os arquivos")

    tk = sub.add_parser("token").add_subparsers(dest="acao", required=True)
    tk.add_parser("listar")
    for acao in ("criar", "revogar"):
        tk.add_parser(acao).add_argument("nome")

    sg = sub.add_parser("segredo").add_subparsers(dest="acao", required=True)
    sg.add_parser("listar")
    for acao in ("gravar", "trocar", "remover"):
        sg.add_parser(acao).add_argument("nome")

    a = ap.parse_args(argv)
    cfg = carregar()

    try:
        if a.cmd == "servir":
            cmd_servir(cfg)
        elif a.cmd == "lastro":
            from .lastro import rodar
            rodar(cfg)
        elif a.cmd == "desligar":
            cfg.trava.parent.mkdir(parents=True, exist_ok=True)
            cfg.trava.touch()
            print(f"desligado (trava em {cfg.trava}); tudo responde 503")
        elif a.cmd == "ligar":
            cfg.trava.unlink(missing_ok=True)
            print("ligado")
        elif a.cmd == "estado":
            print(f"estado: {'DESLIGADO' if cfg.trava.exists() else 'ligado'}")
            print(f"home: {cfg.home}\nendereço: {cfg.host}:{cfg.porta}  domínio: {cfg.dominio or '-'}")
            print(f"cofre: {cfg.cofre_tipo}  auditoria: {cfg.auditoria}")
            print(f"tokens: {', '.join(Tokens(cfg.tokens).nomes()) or 'nenhum'}")
        elif a.cmd == "token":
            tokens = Tokens(cfg.tokens)
            if a.acao == "listar":
                print("\n".join(tokens.nomes()) or "nenhum token")
            elif a.acao == "criar":
                token = tokens.criar(a.nome)
                print(f"token '{a.nome}' criado. Guarde agora, ele não será mostrado de novo:\n")
                print(f"  {token}\n")
                base = f"https://{cfg.dominio}" if cfg.dominio else f"http://{cfg.host}:{cfg.porta}"
                print(f"claude.ai (connector):  {base}/mcp/<token>/")
                print(f"Claude Code:            claude mcp add --transport http mcpires {base}/mcp "
                      f"--header \"Authorization: Bearer <token>\"")
            else:
                tokens.revogar(a.nome)
                print(f"token '{a.nome}' revogado")
        elif a.cmd == "segredo":
            cofre = abrir_cofre(cfg)
            if a.acao == "listar":
                print("\n".join(cofre.nomes()) or "cofre vazio")
            elif a.acao == "gravar":
                if cofre.existe(a.nome):
                    raise SystemExit(f"{a.nome} já existe; use 'trocar'")
                cofre.gravar(a.nome, _ler_valor(a.nome))
                print(f"{a.nome} gravado")
            elif a.acao == "trocar":
                if not cofre.existe(a.nome):
                    raise SystemExit(f"{a.nome} não existe; use 'gravar'")
                cofre.gravar(a.nome, _ler_valor(a.nome))
                print(f"{a.nome} trocado")
            else:
                cofre.remover(a.nome)
                print(f"{a.nome} removido")
    except (ErroToken, ErroCofre) as e:
        print(f"erro: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
