# Decisões tomadas fora da SPEC

Formato: data · decisão · motivo. Mudar qualquer uma é editar aqui no mesmo PR.

| Data | Decisão | Motivo |
| --- | --- | --- |
| 2026-10-17 | A fábrica mora em `MCPIRES/fabrica/`, ao lado do MCP, e não num repositório novo | O Kalleb pediu "no meu repo, afastado da factory atual". Ficar junto do MCP deixa o próximo passo óbvio: o MCP chamar a CLI da fábrica (ferramentas `fabrica_*`) |
| 2026-10-17 | T01–T04 numa branch só, um commit por tarefa, em vez de um PR por tarefa | Repositório novo e sem CI ainda; um PR por tarefa só vale depois da T08 (workflow de PR) |
| 2026-10-17 | Sem o hook `commit-msg` que reescreve a assinatura para `James.V1` | É regra do repositório do Thiago; neste repositório pessoal a assinatura fica a critério do Kalleb |
| 2026-10-17 | `outputEscape: "escape"` no Liquid e filtro próprio `uri` (encodeURIComponent) | O liquidjs não escapa HTML por padrão (um `<script>` no JSON entraria cru) e o `url_encode` dele troca espaço por `+`, que pode aparecer literal na mensagem do WhatsApp |
| 2026-10-17 | URLs montadas com `assign`, nunca `capture` | `capture` escapa e o `{{ }}` escapa de novo (`&amp;amp;`) |
| 2026-10-17 | `exemplo.json` é uma academia fictícia ("Arena Exemplo") com as 3 fotos Pexels que o Coliseu da referência já usa | Fotos verificadas (HTTP 200) sem precisar de chave do Pexels; descrições escritas olhando cada foto |
| 2026-10-17 | `playwright` fixado em 1.56 | Casa com o Chromium 1194 já instalado na máquina de desenvolvimento; não baixa navegador |
| 2026-10-17 | Título da chamada final "Fale com a gente" em vez de "Fale com a {nome}" | O artigo "a" não serve para todo nome de negócio |
| 2026-10-17 | `validar --arquivo` confere o slug declarado no próprio arquivo | O exemplo do molde não mora em `clientes/`, então não há nome de arquivo para comparar |
| 2026-10-17 | Custo zero: a "factory" roda no GitHub Actions com o Claude Code da assinatura (`CLAUDE_CODE_OAUTH_TOKEN`), sem máquina própria | Pedido do Kalleb ("quero zero custo"). Limites: 2.000 min/mês em repositório privado, teto de 6 h por job e o limite de uso da assinatura |
| 2026-10-17 | Na esteira de pedido, a IA só edita `fabrica/clientes/<slug>.json`; slug, build, avaliação e PR são passos determinísticos do workflow, e um passo de guarda reprova qualquer outro arquivo alterado | O modelo é o gerador; o avaliador e a guarda são o que decide (doutrina "engines, não conversadores") |
| 2026-10-17 | Esteira de pedido só aceita issue de dono/colaborador | O corpo da issue vai para o prompt; issue de estranho seria instrução de estranho |
| 2026-10-17 | Sem chave do Pexels, o agente mantém as fotos do exemplo e as põe em `confirmar` | Foto inventada quebraria a página; foto do exemplo é real e o humano troca pela do cliente |
| 2026-10-18 | Sem `publicados/` commitado: o estado de publicação é o `status` no JSON do cliente (ativo = no ar, pausado = fora) | Commitar o registro exigiria o robô empurrar na `main`, contra a regra 8 do CLAUDE.md; e duas fontes de verdade (JSON + registro) divergiriam. `remover` agora recusa cliente `ativo` |
| 2026-10-18 | `FABRICA_DOMINIO=<conta>.workers.dev` publica no endereço grátis `fab-<slug>.<conta>.workers.dev`, sem rota de domínio | Custo zero até o cliente querer domínio próprio; o padrão segue `genesisinnovation.io` (SPEC §1) |
| 2026-10-18 | `deploy.yml` sem token da Cloudflare termina verde, com "publicação pulada" no resumo | Vermelho permanente por falta de configuração ensina a ignorar vermelho |
| 2026-10-18 | Regra "quais clientes uma mudança afeta" virou o comando `afetados`, usado pelo CI e pelo deploy | Era shell duplicado nos dois workflows (regra "reuse antes de criar") |
| 2026-10-18 | `wrangler` 4 como devDependency, chamado com `npx --no-install` | Versão fixa no lockfile; nada é baixado na hora do deploy |
| 2026-10-18 | Ajuste: o agente edita o JSON direto (Claude Code), sem o comando `ajustar` com JSON Patch da SPEC §7.4 | A guarda (só o JSON do cliente pode mudar) + o diff do PR já dão o que o JSON Patch daria: estrago limitado e mudança legível. Menos uma peça |
| 2026-10-18 | Passos comuns de pedido e ajuste numa ação composta (`.github/actions/cliente-pr`) | Uma cópia só da regra agente → guarda → avaliar → PR |
| 2026-10-18 | Ajuste que o agente não consegue fazer no schema não abre PR: comenta na issue e marca `humano` | Pedido fora do molde é sinal de produto (campo novo para todos ou projeto pago), não um PR vazio |
| 2026-10-18 | Disponibilidade do relatório vem das issues "Fora do ar: <slug>" (abertura = queda, fechamento = volta), não de checks gravados | Sem banco: o GitHub já guarda o histórico. Resolução de 3 h (intervalo do monitor), declarada no relatório |
| 2026-10-18 | Monitor a cada 3 h, não 30 min | Em repositório privado o grátis é 2.000 min/mês: 30 min gastaria ~1.440, 3 h gasta ~240 |
| 2026-10-18 | Monitor confere só disponibilidade (`--so-disponibilidade`), sem exigir o hash do último build | Deploy atrasado não é queda; abrir "fora do ar" por isso seria alarme falso |
| 2026-10-18 | Título do PR de ajuste = título da issue | É o texto que aparece em "Ajustes do mês" no relatório do cliente |

## 2026-10-19 — Worker de pedidos (T15)

- **A issue sai no formato do template `pedido-site`, com a etiqueta `pedido-site`.** O SPEC pedia um bloco ```json e a etiqueta `pedido`. Mudou porque a esteira que existe lê o formato do template (`lerBriefing`). Um formato só elimina uma segunda leitura que divergiria. O teste `corpo da issue do formulário é lido igual pela esteira pedido-site` garante isso.
- **A página fica em `worker-pedidos/src/pagina.mjs`, não em `public/pedir.html`.** A chave pública do Turnstile entra no HTML, e o mesmo código precisa rodar no Worker e no teste em Node.
- **Sem `TURNSTILE_SECRET` ou `GITHUB_TOKEN`, o Worker responde 503.** Aceitar pedido sem anti-spam gastaria o agente com robô.
- **"#" no começo de linha é removido de todo texto livre.** Um valor com `### WhatsApp` criaria um campo novo na issue e trocaria o número do cliente.
- **Número começando com `+` que não é `+55` é recusado.** `+1 415 555 0100` tem 11 dígitos e passaria como DDD 14.
