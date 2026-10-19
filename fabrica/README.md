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
| T05–T06 | Avaliador (heurísticas, axe, Lighthouse) | feito |
| T07 | Fotos (Pexels/Unsplash por variável de ambiente) | feito |
| T08 | CI de PR (`.github/workflows/fabrica.yml`) | feito |
| T14–T16 | Pedido → agente preenche o JSON → PR (`pedido-site.yml`) | feito, falta o token do Claude |
| T09–T11 | Publicar, despublicar e conferir na Cloudflare (`deploy.yml`) | feito, falta o token grátis da Cloudflare |
| T17 | Ajustes por agente (`ajuste.yml`) | feito, falta o token do Claude |
| T18–T19 | Monitor a cada 3 h, avaliação semanal e relatório mensal | feito |
| T12 | Métricas da factory | no MCP (`factory_metricas`), a fazer |

## Uso

```bash
cd fabrica
npm install
npm test                                   # node --test

node bin/fabrica.mjs --help
node bin/fabrica.mjs novo meu-cliente      # cria clientes/meu-cliente.json a partir do exemplo
node bin/fabrica.mjs validar meu-cliente   # confere o schema
node bin/fabrica.mjs build meu-cliente     # gera dist/meu-cliente/index.html
node bin/fabrica.mjs avaliar meu-cliente   # mede e aprova ou reprova
node bin/fabrica.mjs publicar meu-cliente  # põe no ar e confere (precisa CLOUDFLARE_API_TOKEN e CLOUDFLARE_ACCOUNT_ID)
```

Códigos de saída: `0` ok, `1` dado do cliente, `2` uso, `3` ambiente, `4` externo.

## Formulário público de pedido (`worker-pedidos/`)

O cliente preenche `GET /`; o Worker valida, confere o Turnstile e abre a issue `pedido-site`, que a esteira já transforma em PR. Custo: plano grátis da Cloudflare (Workers + Turnstile).

Ligar (uma vez):

1. Cloudflare → Turnstile → criar widget para o host do Worker. Troque `TURNSTILE_SITE_KEY` em `worker-pedidos/wrangler.jsonc` pela chave pública.
2. GitHub → fine-grained PAT só neste repositório, permissão **Issues: Read and write**.
3. `npx wrangler secret put TURNSTILE_SECRET -c worker-pedidos/wrangler.jsonc` e `... secret put GITHUB_TOKEN ...`.
4. `npm run pedidos:publicar`. Inversa: `npm run pedidos:despublicar`.

Testar local: crie `worker-pedidos/.dev.vars` (ignorado pelo git) com `TURNSTILE_SECRET=1x0000000000000000000000000000000AA` (chave de teste da Cloudflare, sempre passa) e `GITHUB_TOKEN=...`, e rode `npm run pedidos:dev`.

