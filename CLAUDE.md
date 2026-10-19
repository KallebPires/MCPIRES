# MCPIRES: regras para quem trabalha aqui (humano ou agente)

Três peças, um repositório:

| Pasta | O que é | Como testar |
| --- | --- | --- |
| `mcpires/`, `tests/`, `deploy/` | O MCP pessoal do Kalleb (Python, SDK `mcp`) | `python -m pip install -e ".[dev]" && python -m pytest -q` |
| `fabrica/` | A Fábrica de Sites: JSON do cliente + molde → site avaliado. Especificação em `fabrica/SPEC.md` | `cd fabrica && npm ci && npm test` |
| `.github/workflows/` | A factory sem máquina: issue `agente` → Claude Code → PR; issue `pedido-site` → site → PR | YAML válido + rodar numa issue de teste |

## Regras

1. **Meça antes de afirmar.** "Funciona" exige o comando que prova, colado no PR.
2. **Determinismo primeiro.** Regra vira teste, script ou schema. IA só onde não há regra (preencher o JSON de um cliente, aplicar um pedido em linguagem natural).
3. **Cliente é configuração, nunca fork.** Nada de HTML/CSS por cliente; falta algo no molde = campo novo opcional no schema, para todos.
4. **Toda ferramenta que cria nasce com a inversa** (novo/remover, publicar/despublicar, ligar/desligar).
5. **"Enviado" não é "entregue".** Confira o estado depois (URL abre, hash bate, teste passa).
6. **Segredo nunca na tela nem no repositório.** Variável de ambiente ou secret do GitHub; para provar que existe, imprima o tamanho.
7. **Teste com nome do defeito** que ele impede; **comentário explica o porquê**.
8. **Nunca faça push na `main`.** Trabalhe numa branch e abra PR. O agente mergeia o PR **só com CI verde no último commit** (Kalleb, 2026-10-19: "pode mergear sempre, se for no MCPIRES"). Pilha de PRs: merge commit na ordem da pilha, nunca squash.
9. Decisão tomada fora da especificação vai para `fabrica/DECISOES.md` (data, decisão, motivo).
