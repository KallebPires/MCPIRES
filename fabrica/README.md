# Fábrica de Sites

Um JSON por cliente + um molde = um site estático, avaliado e publicado sem
ninguém escrever HTML. A especificação completa está em [`SPEC.md`](SPEC.md),
e as decisões tomadas fora dela em [`DECISOES.md`](DECISOES.md).

## Estado

| Tarefa | O quê | Estado |
| --- | --- | --- |
| T01 | Esqueleto e CLI | feito |
| T02 | Schema do cliente | feito |
| T03 | Molde `servico-local` + exemplo | feito |
| T04 | Build determinístico | feito |
| T05 | Avaliador (heurísticas + axe) | em andamento |
| T06–T20 | Lighthouse, fotos, CI, publicação, intake, agente, operação | a fazer (SPEC §8) |

## Uso

```bash
cd fabrica
npm install
npm test                                   # node --test

node bin/fabrica.mjs --help
node bin/fabrica.mjs novo meu-cliente      # cria clientes/meu-cliente.json a partir do exemplo
node bin/fabrica.mjs validar meu-cliente   # confere o schema
node bin/fabrica.mjs build meu-cliente     # gera dist/meu-cliente/index.html
```

Códigos de saída: `0` ok, `1` dado do cliente, `2` uso, `3` ambiente, `4` externo.
