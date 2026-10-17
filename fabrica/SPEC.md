# Spec para o agente: Fábrica de Sites enxuta

## 0. Como usar este documento

Esta aba é a especificação completa para um agente de IA (Claude Code, Codex, Qwen) construir a fábrica enxuta do zero até o primeiro cliente no ar. Exporte-a em Markdown, salve como `SPEC.md` na raiz do repositório novo e cole o prompt abaixo na primeira sessão.

```text
Você vai construir a Fábrica de Sites enxuta descrita em SPEC.md.

Antes de escrever código:
1. Leia SPEC.md inteiro.
2. Clone https://github.com/thiagopatzdorf/fabrica-de-sites (somente leitura)
   em ../referencia. As peças a copiar estão listadas na seção 9 da SPEC.
   Nunca abra PR, branch ou push nesse repositório.

Depois, execute as tarefas da seção 8 EM ORDEM, uma por PR:
- Uma tarefa = uma branch `tarefa/TNN-<nome>` = um PR.
- Só avance quando o critério de aceite da tarefa passar. Cole a saída
  do comando de aceite na descrição do PR como prova.
- Se uma decisão não estiver na SPEC, não invente: escolha a opção mais
  simples e reversível, registre em DECISOES.md (data, decisão, motivo) e
  siga.
- Se precisar de algo que não tem (segredo, conta, domínio), pare a
  tarefa e liste TUDO o que falta numa mensagem só.
- Nunca imprima segredo. Para provar que existe, imprima o tamanho.
- Nunca faça deploy manual. Publicação só pelo workflow de merge.
```

### Regras de trabalho (valem para toda tarefa)

- **Determinismo primeiro.** Tudo que pode ser regra vira código testado. LLM só entra em dois lugares: rascunhar o JSON de um cliente novo (T14) e aplicar ajustes pedidos em linguagem natural (T17).
- **Cliente é configuração.** Nunca crie HTML, CSS ou molde para um cliente específico. Se um cliente precisa de algo que o molde não tem, a resposta é um campo novo no schema, opcional, disponível para todos.
- **Toda ferramenta que cria nasce com a inversa.** `publicar` vem com `despublicar`; `novo` vem com `remover`.
- **"Enviado" não é "entregue".** Todo passo que muda algo fora do repo confere o estado depois (URL abre, conteúdo bate) e falha se não bater.
- **Teste com nome do defeito**, não da função: `whatsapp_sem_ddd_e_recusado`, não `test_schema_3`.
- **Comentário explica o porquê**: qual defeito aquela linha impede.
- **Idioma:** código, nomes e mensagens em português, como na referência. Mensagens de erro dizem o campo, o valor esperado e como corrigir, sem repetir dado pessoal do cliente.
- **Commits** terminam com `Co-Authored-By: James.V1 <noreply@factory.mybagcenter.com>`.

## 1. Decisões fixadas

O agente não rediscute estas escolhas. Cada uma tem o motivo ao lado; mudar exige registro em `DECISOES.md` e aprovação humana.

| Tema | Decisão | Motivo |
| --- | --- | --- |
| Runtime | Node.js 22 LTS, ESM (`"type": "module"`), npm | Igual à referência; nada de build de TypeScript para rodar |
| Tipagem | JavaScript com JSDoc + `// @ts-check`; schema em Zod 3 | Erros de tipo no editor sem etapa de compilação |
| Molde | Liquid via `liquidjs` 10 | O molde de partida já é Liquid; um formato só |
| Validação | `zod` 3 | Mesmo padrão de `packages/fabrica-sites/schema` |
| Navegador | `playwright` 1.x com Chromium | O avaliador da referência já usa |
| Acessibilidade | `axe-core` 4 | Idem |
| Performance | `lighthouse` 12, 3 corridas, celular 390×844 | Mesma config de `lighthouserc.json` da referência |
| Testes | `node --test` (nativo) | Zero dependência extra |
| Hospedagem | Cloudflare Workers com Static Assets, um Worker por cliente (`fab-<slug>`), via `wrangler` | A conta já é paga; HTML estático, sem servidor para cuidar |
| Endereço | `<slug>.genesisinnovation.io` como domínio customizado do Worker; domínio do cliente depois | Site no ar no dia 1, sem esperar DNS do cliente |
| CI/CD | GitHub Actions | Merge na `main` = deploy |
| Fotos | Pexels (1ª) e Unsplash (2ª), resolvidas **uma vez** no rascunho e gravadas como URL no JSON | O build fica determinístico e offline |
| LLM | API compatível com OpenAI, configurada por `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`. Padrão: NVIDIA NIM `nvidia/nemotron-3-super-120b-a12b` com `chat_template_kwargs: {"thinking": false}` | Já provado em `apps/sites/geracao_site.py`; trocar de fornecedor é trocar variável |
| Banco | **Nenhum.** Estado = arquivos no git + issues do GitHub | Menos uma peça para operar; o histórico do git é a auditoria |
| Nicho padrão | Serviços locais (academia, clínica, estúdio, escritório), molde `servico-local` | O arquétipo que o molde de partida já cobre |
| Conversão | Botão de WhatsApp como ação principal em todo o site | É como PME brasileira vende |

## 2. Estrutura do repositório

Tudo que o sistema sabe mora nestes arquivos. Não há banco: um cliente existe se existe `clientes/<slug>.json`.

```text
minha-fabrica/
├─ SPEC.md                    # este documento
├─ DECISOES.md                # decisões tomadas fora da SPEC (data, decisão, motivo)
├─ package.json               # scripts: test, fabrica
├─ bin/
│  └─ fabrica.mjs              # CLI única; despacha para lib/comandos/*
├─ lib/
│  ├─ schema/cliente.mjs       # schema Zod do cliente + validar()
│  ├─ build.mjs                # JSON + molde -> dist/<slug>/
│  ├─ hash.mjs                 # hash canônico das entradas do build
│  ├─ imagens.mjs              # Pexels/Unsplash por variável de ambiente
│  ├─ avaliador/
│  │  ├─ heuristicas.mjs       # copiado da referência
│  │  ├─ rede.mjs              # copiado da referência
│  │  ├─ regras.mjs            # regras duras (bloqueiam) + avisos
│  │  └─ avaliar.mjs           # orquestra: heurísticas + axe + Lighthouse
│  ├─ publicar/
│  │  ├─ wrangler.mjs          # gera wrangler.jsonc por cliente e chama wrangler
│  │  └─ conferir.mjs          # busca a URL e confere o hash
│  ├─ rascunho/
│  │  ├─ llm.mjs               # cliente OpenAI-compatível, sem SDK
│  │  ├─ prompt.mjs            # monta o prompt a partir do briefing + exemplo
│  │  └─ rascunhar.mjs         # briefing -> JSON válido (até 3 tentativas)
│  ├─ metricas.mjs             # grava e agrega metricas/eventos.jsonl
│  └─ comandos/                # um arquivo por subcomando da CLI
├─ moldes/
│  └─ servico-local/
│     ├─ index.liquid
│     ├─ partials/whatsapp-icon.liquid
│     └─ exemplo.json         # cliente fictício completo; usado em teste e no prompt
├─ clientes/
│  └─ <slug>.json              # um por cliente real
├─ publicados/
│  └─ <slug>.json              # registro: URL, hash e data do último deploy conferido
├─ relatorios/<slug>/         # relatório do avaliador por build e o mensal
├─ metricas/eventos.jsonl     # uma linha por evento (seção 7)
├─ worker-pedidos/            # Worker que recebe o formulário e abre issue
│  ├─ src/index.mjs
│  ├─ public/pedir.html
│  └─ wrangler.jsonc
├─ .github/
│  ├─ workflows/{pr,deploy,pedido,ajuste,monitor,semanal,mensal}.yml
│  ├─ ISSUE_TEMPLATE/{pedido,ajuste}.yml
│  └─ CODEOWNERS               # moldes/ e lib/ exigem humano
├─ .githooks/commit-msg       # assinatura James.V1
└─ test/                      # *.test.mjs, espelhando lib/
```

`dist/` e `node_modules/` ficam no `.gitignore`. `relatorios/` e `publicados/` são commitados pelos workflows: são a memória do sistema.

## 3. Contrato de dados: o JSON do cliente

O schema é o produto tanto quanto o molde: ele impede que um dado ruim vire um site ruim. Implemente em `lib/schema/cliente.mjs` com Zod em modo `.strict()` (chave desconhecida = erro). O build **nunca** renderiza um JSON que não passou.

### Campos

| Campo | Tipo e limite | Obrigatório | Onde aparece |
| --- | --- | --- | --- |
| `versao` | literal `1` | sim | — (permite migrar o schema no futuro) |
| `slug` | `^[a-z0-9]+(-[a-z0-9]+)*$`, 3–40 chars, igual ao nome do arquivo | sim | subdomínio, nome do Worker |
| `molde` | enum `["servico-local"]` | sim | escolhe `moldes/<molde>/index.liquid` |
| `status` | enum `rascunho`, `ativo`, `pausado` | sim | só `ativo` publica |
| `marca.nome` | 2–40 chars | sim | `<title>`, nav, rodapé, JSON-LD |
| `marca.descricao` | 50–160 chars | sim | `<meta name="description">`, Open Graph |
| `marca.cidade` / `marca.uf` | texto / enum das 27 UFs | sim | rodapé, JSON-LD, SEO local |
| `contato.whatsapp` | `^55\d{10,11}$` (DDI + DDD + número) | sim | todo botão de ação: `https://wa.me/<número>?text=<mensagem>` |
| `contato.mensagem_whatsapp` | 10–120 chars | sim | texto pré-preenchido da conversa |
| `contato.telefone_exibicao` | texto livre, 8–20 chars | sim | rodapé |
| `contato.endereco` | 10–120 chars | não | rodapé, JSON-LD, link do Google Maps |
| `contato.instagram` | `^[A-Za-z0-9._]{1,30}$` | não | rodapé |
| `contato.horario` | lista de `{dias, horas}`, até 7 | não | rodapé, JSON-LD `openingHours` |
| `tema.cor_primaria` / `tema.cor_primaria_escura` | hex `#rrggbb` | sim | CSS `--primary`, `--primary-dark` |
| `tema.fonte` | enum de fontes Google aprovadas (ver abaixo) | sim | CSS + link do Google Fonts |
| `hero.titulo` | 10–60 chars | sim | `<h1>` (o único) |
| `hero.subtitulo` | 40–200 chars | sim | abaixo do h1 |
| `hero.foto` | `{url https, alt 5–140, credito}` | sim | foto de fundo do topo |
| `hero.botao` | 3–30 chars | sim | botão WhatsApp no topo |
| `sobre` | `{titulo 5–60, texto 80–500, foto}` | sim | seção "sobre" |
| `servicos` | 2–9 itens `{nome 3–40, descricao 20–160, preco?}` | sim | seção de serviços/planos |
| `servicos[].preco` | `{valor_centavos int ≥ 0, periodo? "mês"/"aula"/"sessão"}` ou o literal `"sob consulta"` | não | formatado como `R$ 1.234,00` pelo molde |
| `servicos[].destaque` | boolean, no máximo 1 `true` | não | selo "Mais procurado" |
| `diferenciais` | `{foto, itens}`, com `itens` de 3 a 6 `{titulo 3–40, texto 20–160}` | sim | seção de diferenciais |
| `depoimentos` | 0–6 itens `{texto 20–280, nome 2–40, papel? 2–40}` | não | seção some se vazio |
| `faq` | 0–10 itens `{pergunta 10–120, resposta 20–500}` | não | seção some se vazio |
| `confirmar` | lista de caminhos de campo (ex. `"contato.endereco"`) | não | **não aparece**; o PR lista o que o humano precisa confirmar com o cliente |

**Fontes aprovadas:** `Inter`, `Manrope`, `DM Sans`, `Encode Sans`, `Playfair Display`, `Lora`, `Montserrat`, `Poppins`. Cada uma mapeia para a string de família do Google Fonts numa tabela dentro do schema; o JSON nunca carrega URL de fonte.

### Regras entre campos (`.superRefine`)

- `slug` igual ao nome do arquivo (o build passa o nome esperado).
- No máximo um serviço com `destaque: true`.
- Contraste de texto branco sobre `cor_primaria` ≥ 4,5:1 (função de luminância relativa WCAG em `lib/schema/contraste.mjs`). Se falhar, a mensagem sugere escurecer a cor.
- Toda `foto.url` começa com `https://images.pexels.com/` ou `https://images.unsplash.com/`. Foto de outra origem só com `foto.licenca` preenchido.
- `status: "ativo"` exige `confirmar` vazio. Ninguém publica dado não confirmado. Uma foto pode ser \`{busca: "termos em inglês"}\` enquanto o cliente está em \`rascunho\`; o comando \`fotos\` troca pela URL real, e o build recusa foto sem \`url\`.

### Exemplo mínimo válido (`moldes/servico-local/exemplo.json`)

```json
{
  "versao": 1,
  "slug": "studio-exemplo",
  "molde": "servico-local",
  "status": "rascunho",
  "marca": {
    "nome": "Studio Exemplo",
    "descricao": "Pilates e treino funcional em turmas pequenas no centro de Joinville, com avaliação inicial gratuita.",
    "cidade": "Joinville",
    "uf": "SC"
  },
  "contato": {
    "whatsapp": "5547999990000",
    "mensagem_whatsapp": "Olá! Vi o site e quero agendar uma aula experimental.",
    "telefone_exibicao": "(47) 99999-0000"
  },
  "tema": { "cor_primaria": "#2f5d50", "cor_primaria_escura": "#1f3f36", "fonte": "Manrope" },
  "hero": {
    "titulo": "Seu corpo forte, sem pressa",
    "subtitulo": "Aulas de pilates e funcional com no máximo 6 alunos por turma e acompanhamento de perto.",
    "foto": { "url": "https://images.pexels.com/photos/0000000/exemplo.jpeg", "alt": "Aluna fazendo pilates no reformer", "credito": "Pexels" },
    "botao": "Agendar aula experimental"
  },
  "sobre": { "titulo": "Um estúdio pequeno de propósito", "texto": "…", "foto": { "url": "…", "alt": "…", "credito": "Pexels" } },
  "servicos": [
    { "nome": "Pilates", "descricao": "…", "preco": { "valor_centavos": 32000, "periodo": "mês" }, "destaque": true },
    { "nome": "Funcional", "descricao": "…", "preco": "sob consulta" }
  ],
  "diferenciais": { "foto": { "url": "…", "alt": "…", "credito": "Pexels" }, "itens": [ { "titulo": "…", "texto": "…" } ] },
  "depoimentos": [],
  "faq": [],
  "confirmar": ["contato.whatsapp", "servicos.0.preco"]
}
```

O arquivo real do exemplo não pode ter `…`: o T03 exige que ele passe no schema.

## 4. O molde `servico-local`

O ponto de partida é `apps/sites/templates/servico-fullbleed.liquid` (206 linhas: CSS inline, seções de foto em tela cheia, planos, diferenciais, depoimentos e FAQ). Ele é um protótipo de vitrine e **não pode ir para cliente como está**. Medido na leitura do arquivo:

| Problema no `servico-fullbleed` | O que o `servico-local` faz |
| --- | --- |
| Todos os botões apontam para `#planos`; o do plano aponta para `#` | Todo botão de ação abre `https://wa.me/{{whatsapp}}?text={{mensagem \| url_encode}}` em nova aba, com `rel="noopener"` |
| Nenhum WhatsApp na página | Botão flutuante de WhatsApp fixo no canto (reusar `partials/whatsapp-icon.liquid` e o padrão `wa-float` de `vendas-calma.liquid`) |
| Selo "tokens extraídos · …" no topo | Remover |
| Rodapé "protótipo de vitrine · cor/fonte extraídos…" | Rodapé real: nome, endereço com link do Google Maps, telefone, horário, Instagram, crédito das fotos, "Feito pela Genesis" com link |
| Sem `meta description`, Open Graph, favicon | `<meta name="description">`, `og:title`, `og:description`, `og:image` (= foto do hero), favicon SVG com a inicial da marca na cor primária |
| Sem dados estruturados | `<script type="application/ld+json">` com `LocalBusiness`: nome, telefone, endereço, cidade/UF, horário, URL (o `vendas-calma` já tem um modelo) |
| Rótulos fixos "Planos", "Comunidade", "Matricule-se", "Entrar" | Virão do JSON ou serão neutros ("Serviços", "Depoimentos", "Dúvidas") |
| Preço é texto livre | Formatado pelo molde a partir de `valor_centavos` (`R$ 320,00 /mês`) com filtro Liquid próprio `brl` |
| Seção vazia ainda renderiza título | `{% if depoimentos.size > 0 %}` em volta de depoimentos e FAQ |
| Fotos sem `width`/`height` | `width`, `height`, `loading="lazy"` fora do topo, `fetchpriority="high"` no hero (protege o CLS) |

### O que o molde precisa garantir (o avaliador confere)

- Exatamente um `<h1>` (o `hero.titulo`), `<html lang="pt-BR">`, `<meta name="viewport">`.
- Um botão de WhatsApp visível na primeira tela do celular (390×844).
- Nada de rolagem horizontal em 390 px; alvos de toque ≥ 44 px.
- Uma única família de fonte carregada, com `display=swap`.
- `<meta name="fabrica-build" content="<hash>">` no `<head>`: é como o deploy prova que a versão certa está no ar (seção 7).
- Nenhum JavaScript além de, no máximo, 20 linhas inline (o `<details>` do FAQ funciona sem JS).

### Mapeamento de variáveis

O molde lê o JSON da seção 3 sem tradução intermediária: `{{ marca.nome }}`, `{{ hero.foto.url }}`, `{% for s in servicos %}`. O build injeta só três variáveis extras: `build.hash`, `build.url` (URL pública) e `build.fonte_google` (string do Google Fonts resolvida da tabela de fontes).

## 5. A CLI e o build

Uma CLI só, `node bin/fabrica.mjs <comando>` (atalho `npm run fabrica -- <comando>`). Todo comando aceita `--json` para saída legível por máquina e usa os mesmos códigos de saída.

| Código | Significado |
| --- | --- |
| 0 | Sucesso, com prova (o que foi conferido aparece na saída) |
| 1 | Erro do dado do cliente (schema, avaliador reprovou). Corrigir o JSON resolve |
| 2 | Erro de uso (argumento errado, slug inexistente) |
| 3 | Falta algo do ambiente (segredo, `wrangler`, Chromium). A mensagem lista **tudo** que falta |
| 4 | Falha externa (rede, API, Cloudflare). Pode tentar de novo |

### Comandos

| Comando | Entrada | Faz | Saída |
| --- | --- | --- | --- |
| `validar <slug\|--todos\|--arquivo caminho>` | `clientes/<slug>.json` | Roda o schema | Lista de erros `campo: esperado, recebido (tipo)` |
| `build <slug\|--todos>` | JSON válido + molde | Algoritmo abaixo | `dist/<slug>/index.html`, `dist/<slug>/favicon.svg`; imprime o hash |
| `avaliar <slug> [--url URL] [--rapido]` | `dist/<slug>` ou URL | Seção 6 | `relatorios/<slug>/<hash>.json`; sai 1 se regra dura reprovar |
| `novo <slug>` | — | Copia `moldes/servico-local/exemplo.json` para `clientes/<slug>.json` com `status: rascunho` | Caminho criado |
| `remover <slug>` | slug não publicado | Apaga `clientes/<slug>.json` e `relatorios/<slug>/`. Recusa se existir `publicados/<slug>.json` | — |
| `rascunhar --briefing <arquivo.json>` | Briefing (seção 7) | Seção 7, intake | `clientes/<slug>.json` válido com `confirmar` preenchido |
| `fotos <slug>` | Campos `*.foto.busca` | Troca cada `busca` por `{url, alt, credito}` real (Pexels → Unsplash) | JSON atualizado; sai 3 sem `PEXELS_API_KEY`, 1 se nenhuma foto achada |
| `publicar <slug>` | Build + avaliação aprovada do mesmo hash | Seção 7 | `publicados/<slug>.json` só depois de conferir |
| `despublicar <slug>` | Slug publicado | Apaga o Worker `fab-<slug>`; move o registro para `publicados/_arquivo/<slug>-<data>.json` | Confere que a URL deixou de responder |
| `conferir <slug>` | Registro publicado | Busca a URL, confere status 200 e o `<meta name="fabrica-build">` | Sai 4 se divergir |
| `metricas` | `metricas/eventos.jsonl` | Agrega o painel da seção 7.5. (O comando \`ajustar \<slug> --pedido "\<texto>"\` está descrito em 7.4.) | Tabela ou JSON |

### Algoritmo do `build`

1. Ler `clientes/<slug>.json`; validar com o schema passando o slug esperado. Erro → sai 1, nada é escrito.
2. Recusar se alguma foto ainda tiver `busca` sem `url` (o build nunca chama rede).
3. Calcular `hash = sha256` (primeiros 16 hex) de: JSON canônico do cliente (chaves ordenadas, sem espaços) + conteúdo de todos os arquivos de `moldes/<molde>/` em ordem alfabética + `lib/build.mjs` + versão do `liquidjs` instalada.
4. Renderizar com `liquidjs` (`strictVariables: true`, `strictFilters: true`: variável inexistente no molde é erro, não string vazia).
5. Gerar `favicon.svg` com a inicial da marca.
6. Escrever em `dist/<slug>.tmp/` e renomear para `dist/<slug>/` (nunca deixa build pela metade).
7. Gravar evento `build` em `metricas/eventos.jsonl`.

**Determinismo é requisito testado:** o mesmo JSON + mesmo molde gera bytes idênticos. Nada de data, hora ou número aleatório no HTML.

## 6. O avaliador

O avaliador é a peça que decide se um site pode ir ao ar sem um humano olhando. Ele combina três medidas sem modelo de IA nenhum: heurísticas do DOM (`heuristicas.mjs`, copiado da referência), axe-core e Lighthouse. Cada reprovação sai com o motivo e o número que a causou.

### Como roda

1. Servir `dist/<slug>/` num servidor HTTP local (ou usar `--url` para um site publicado). Reaproveite `servidor()` e `navegador()` de `rede.mjs`: eles resolvem o caso de Chromium sem rede própria atrás de proxy.
2. Medir em celular (390×844) e desktop (1280×900) com `preparar()` + `MEDIR_NO_NAVEGADOR`, como em `apps/sites/bin/avaliar.mjs`.
3. Rodar axe-core no celular.
4. Rodar Lighthouse 3 vezes no celular e usar a **mediana** de cada métrica (pulado com `--rapido`).
5. Aplicar `regras.mjs`: regras duras e avisos abaixo, mais a `nota` de `pontuar()` e `notaFinal()`.

### Regras duras (qualquer uma reprova, sai 1)

| Regra | Limite | Fonte da medida |
| --- | --- | --- |
| Rolagem horizontal no celular | `scrollWidth ≤ largura + 1` | heurísticas |
| Título principal | exatamente 1 `<h1>` | heurísticas |
| Ação na primeira tela do celular | link `wa.me` visível acima de 844 px | heurística nova: procurar `a[href^="https://wa.me/"]` |
| WhatsApp correto | todo `wa.me/<número>` igual a `contato.whatsapp` | heurística nova (pega molde ou JSON trocado) |
| Imagens quebradas | 0 | heurísticas (`imgs - imgsOk`) |
| Imagem sem `alt` | 0 | heurísticas |
| Acessibilidade grave | 0 violações `critical` ou `serious` no axe | axe-core |
| Metadados | `title`, `description`, `lang`, `viewport` presentes | heurísticas (`meta`) |
| Hash do build | `<meta name="fabrica-build">` igual ao hash esperado | heurística nova |
| Estabilidade visual | CLS mediano ≤ 0,1 | Lighthouse |
| Erros de JavaScript | 0 | `pageerror` do Playwright |
| Nota de design | `pontuar().nota ≥ 70` | heurísticas + axe |

### Avisos (aparecem no PR, não bloqueiam)

| Aviso | Limite |
| --- | --- |
| Performance Lighthouse | mediana < 0,9 |
| LCP | mediana > 2,5 s |
| Nota de design | < 85 |
| Alvos de toque pequenos | > 0 |
| Texto abaixo de 12 px | > 0 |
| Linha longa no desktop | > 0 parágrafos com mais de 80 caracteres por linha |

Por que performance só avisa: uma corrida só de Lighthouse oscila demais e já travou PRs na referência sem defeito real. CLS é estável e é o que o usuário sente como "página pulando", por isso bloqueia.

### Relatório (`relatorios/<slug>/<hash>.json`)

```json
{
  "slug": "studio-exemplo",
  "hash": "9f2c1a7b3e5d4c60",
  "aprovado": false,
  "nota": 78,
  "nota_final": 81,
  "reprovacoes": [{ "regra": "acao_na_primeira_tela", "medido": "wa.me no topo em 912 px", "limite": "≤ 844 px" }],
  "avisos": [{ "regra": "lcp", "medido": 3100, "limite": 2500, "unidade": "ms" }],
  "motivos_nota": [{ "desconto": 10, "motivo": "nenhum botão de ação visível na primeira tela do celular" }],
  "lighthouse": { "performance": 0.86, "accessibility": 1, "best-practices": 1, "seo": 1, "cls": 0.02, "lcp_ms": 3100, "corridas": 3 },
  "axe": { "critical": 0, "serious": 0, "moderate": 1, "minor": 0 }
}
```

O comando também imprime um resumo em Markdown (`--markdown`) que o workflow de PR cola como comentário.

## 7. Publicação, intake, ajustes e operação

Todo o ciclo de vida de um cliente roda em GitHub Actions disparados por PR, merge, issue ou agenda. O humano entra em dois pontos: aprovar PR e confirmar com o cliente os campos de `confirmar`.

### 7.1 Publicar

`publicar <slug>` só roda se: `status` é `ativo`, `confirmar` está vazio e existe `relatorios/<slug>/<hash>.json` com `aprovado: true` para o hash do build atual.

1. Gerar `dist/<slug>.wrangler.jsonc`:

```jsonc
{
  "name": "fab-<slug>",
  "compatibility_date": "2026-10-01",
  "assets": { "directory": "./<slug>", "not_found_handling": "404-page" },
  "routes": [{ "pattern": "<slug>.genesisinnovation.io", "custom_domain": true }]
}
```

2. `npx wrangler deploy --config dist/<slug>.wrangler.jsonc` com `CLOUDFLARE_API_TOKEN` e `CLOUDFLARE_ACCOUNT_ID` no ambiente. Worker só de assets, sem código.
3. **Conferir:** até 10 tentativas com 6 s de intervalo, buscar `https://<slug>.genesisinnovation.io/`, exigir status 200 e `<meta name="fabrica-build">` igual ao hash. Depois, `avaliar --url --rapido` contra a URL real.
4. Só então gravar `publicados/<slug>.json`: `{slug, url, hash, worker, commit, publicado_em}`. Se a conferência falhar, sai 4 e nada é gravado.

**Preview (para PR):** `publicar <slug> --preview` publica no Worker `fabp-<slug>` só em `workers.dev`, sem domínio, com um arquivo `_headers` contendo `X-Robots-Tag: noindex` (não muda o HTML nem o hash). O workflow de PR comenta a URL.

**Inversa:** `despublicar <slug>` roda `npx wrangler delete --name fab-<slug> --force`, confere que a URL não devolve mais o hash e move o registro para `publicados/_arquivo/`. Republicar é só `publicar` de novo: o JSON e o molde estão no git.

### 7.2 Workflows

| Arquivo | Dispara em | Faz |
| --- | --- | --- |
| `pr.yml` | `pull_request` | `npm ci`, Chromium em cache, `node --test`; escolhe os clientes afetados (mudou `clientes/x.json` → x; mudou `moldes/` ou `lib/` → todos); para cada um: `validar`, `build`, `avaliar`, `publicar --preview`; comenta o relatório e o link de preview. Reprova PR com label `agente` que toque fora de `clientes/` |
| `deploy.yml` | `push` na `main` (ignora `publicados/**`, `relatorios/**`, `metricas/**`) | Mesma seleção; para clientes `ativo`: build, avaliar, publicar, conferir; `pausado` que estava publicado → `despublicar`. Commita `publicados/`, `relatorios/`, `metricas/` com o bot. `concurrency: deploy-${slug}` |
| `pedido.yml` | issue com label `pedido` | Seção 7.3 |
| `ajuste.yml` | issue com label `ajuste` | Seção 7.4 |
| `monitor.yml` | `cron: "*/30 * * * *"` | `conferir` para cada publicado; 2 falhas seguidas → issue `fora-do-ar` + alerta. Pedido `pedido` aberto há mais de 24 h sem PR → label `atrasado` + alerta |
| `semanal.yml` | segunda-feira | `avaliar --url` completo em cada publicado; regra dura reprovando ou nota caindo mais de 5 pontos → issue |
| `mensal.yml` | dia 1 | Relatório mensal por cliente (7.5) |
| `tempo.yml` | comentário de issue/PR começando com `/tempo` | Registra hora humana: `/tempo 25m confirmei preços com o cliente` → evento `intervencao_humana` |

Alertas vão para `ALERTA_WEBHOOK_URL` (Slack, Discord ou um bot de WhatsApp; o formato é `{texto}`). Sem a variável, o alerta vira só issue.

### 7.3 Intake: do formulário ao PR

**Worker `worker-pedidos`** em `pedidos.genesisinnovation.io`:

- `GET /` serve `public/pedir.html`: nome do negócio, nicho, cidade/UF, WhatsApp, serviços e preços (texto livre), diferenciais, até 3 sites de referência, e-mail de contato, aceite de LGPD. Partir de `apps/sites/templates_jinja/pedir.html`.
- `POST /pedido` valida os campos, confere o Cloudflare Turnstile (anti-spam gratuito), gera o slug a partir do nome e cria uma issue no repositório pela API do GitHub com label `pedido` e o briefing num bloco \`\`\`json. Token: fine-grained PAT com só `issues: write` neste repositório, guardado como secret do Worker. Responde ao visitante com o número do pedido.

**`pedido.yml`** lê o briefing da issue e roda:

1. `rascunhar --briefing`: monta o prompt com (a) regras fixas, (b) o JSON Schema gerado do Zod (`zod-to-json-schema`), (c) `exemplo.json` como forma exata, (d) o briefing. Pede **só JSON**.
2. Valida a resposta. Inválida → reenvia com a lista exata de erros, até 3 tentativas no total. Ainda inválida → comenta na issue, label `humano`, sai 1.
3. Regras do prompt, que também são checadas em código depois: nunca inventar telefone, endereço, preço ou depoimento. Dado ausente no briefing → campo opcional omitido, ou valor plausível **e** o caminho em `confirmar`. `depoimentos` sempre `[]` se o briefing não trouxer. Fotos sempre como `{busca}`.
4. `fotos <slug>`, `build`, `avaliar`, `publicar --preview`.
5. Abre PR `cliente/<slug>` com: link de preview, relatório do avaliador e uma checklist gerada de `confirmar` (`- [ ] contato.whatsapp`). Comenta o link do PR na issue.
6. Grava eventos `pedido_recebido`, `rascunho_pronto` (tentativas, tokens de entrada e saída, segundos).

O humano confirma os dados com o cliente, esvazia `confirmar`, muda `status` para `ativo` e mergeia. O `deploy.yml` publica.

### 7.4 Ajustes pelo agente

Issue template `ajuste`: campo `slug` e campo `pedido` em texto ("trocar o horário de sábado para 8h–12h").

`ajuste.yml` roda `fabrica ajustar <slug> --pedido "<texto>"`:

1. Envia ao LLM o JSON atual, o schema e o pedido; pede um **JSON Patch** (RFC 6902), não o arquivo inteiro. Isso limita o estrago e deixa o diff legível.
2. Aplica o patch, valida, builda, avalia. Patch que reprova volta ao LLM com o erro, até 3 tentativas.
3. Se o pedido não cabe no schema ("quero uma página de blog"), o LLM responde `{"precisa_humano": "<motivo>"}` → comentário na issue, label `humano`. Isso é sinal de produto: vira candidato a campo novo ou a projeto pago.
4. Abre PR com label `agente`, preview e relatório. Merge por humano.

`CODEOWNERS` exige revisão humana em `moldes/`, `lib/` e `.github/`. O `pr.yml` reprova PR `agente` que toque fora de `clientes/`.

### 7.5 Operação mensal e métricas

**Relatório mensal** (`moldes/_relatorio/mensal.liquid` → `relatorios/<slug>/mensal-AAAA-MM.html`): disponibilidade do mês (dos eventos do monitor), nota atual e variação, ajustes feitos e quem fez (agente ou humano), próximas sugestões (avisos do avaliador). O workflow anexa o link numa issue `relatorio-mensal` para o humano enviar; o envio automático por e-mail fica para depois do primeiro cliente.

**`metricas/eventos.jsonl`**, uma linha por evento: `{"ts": "<ISO>", "evento": "<nome>", "slug": "<slug>", "dados": {}}`.

| Evento | Dados |
| --- | --- |
| `pedido_recebido` | número da issue |
| `rascunho_pronto` | tentativas, tokens\_entrada, tokens\_saida, segundos |
| `build` | hash |
| `avaliacao` | hash, aprovado, nota |
| `publicado` / `despublicado` | hash, url |
| `conferencia_falhou` | url, status, motivo |
| `ajuste_aberto` / `ajuste_mergeado` | issue, por (`agente` ou `humano`) |
| `intervencao_humana` | minutos, motivo |

`fabrica metricas` calcula, por cliente e no total: mediana do tempo pedido → publicado, rodadas de avaliador até verde, minutos humanos por site, custo de LLM (tokens × preço em `metricas/precos.json`), % de ajustes feitos pelo agente, disponibilidade em 30 dias.

## 8. Plano de tarefas

Vinte tarefas, cada uma do tamanho de um PR. A ordem constrói primeiro o que dá garantia (schema, build, avaliador) e por último o que usa LLM. A coluna "Bloqueio" marca o que precisa de um humano antes de começar; o agente pede tudo de uma vez na T01.

| ID | Tarefa | Arquivos | Aceite (comando que prova) | Bloqueio |
| --- | --- | --- | --- | --- |
| T01 | Esqueleto: `package.json` (ESM, Node ≥ 22), `.gitignore`, hook `commit-msg`, `DECISOES.md`, `bin/fabrica.mjs` com `--help` e os códigos de saída | `package.json`, `bin/`, `.githooks/` | `node bin/fabrica.mjs --help` sai 0; `node bin/fabrica.mjs xyz` sai 2; `npm test` verde | — |
| T02 | Schema do cliente com regras entre campos, contraste WCAG e tabela de fontes | `lib/schema/*.mjs`, `test/schema.test.mjs` | `node --test test/schema.test.mjs` com os testes da seção 9 | — |
| T03 | Molde `servico-local` a partir do `servico-fullbleed` com todas as mudanças da seção 4; `exemplo.json` válido, sem `…` | `moldes/servico-local/` | `fabrica validar --arquivo moldes/servico-local/exemplo.json` sai 0 | — |
| T04 | Build determinístico com hash, `strictVariables` e escrita atômica; comandos `validar`, `novo`, `remover`, `build` | `lib/build.mjs`, `lib/hash.mjs`, `lib/comandos/` | `fabrica novo demo && fabrica build demo` gera `dist/demo/index.html`; teste `build_repetido_gera_bytes_identicos` | — |
| T05 | Avaliador sem Lighthouse: copiar `heuristicas.mjs` e `rede.mjs`, axe, regras duras e avisos, relatório JSON e Markdown | `lib/avaliador/` | `fabrica avaliar demo --rapido` sai 0 e grava o relatório; fixture com contraste ruim sai 1 com o motivo | — |
| T06 | Lighthouse com 3 corridas, mediana, CLS como regra dura | `lib/avaliador/avaliar.mjs` | Relatório de `fabrica avaliar demo` tem `lighthouse.corridas: 3` | — |
| T07 | Fotos: Pexels → Unsplash por variável de ambiente; comando `fotos` | `lib/imagens.mjs` | Sem chave sai 3; com chave, toda `busca` vira `{url, alt, credito}` | `PEXELS_API_KEY` |
| T08 | Workflow de PR com seleção de clientes afetados e comentário do relatório | `.github/workflows/pr.yml` | PR de teste mudando `clientes/demo.json` recebe o comentário | — |
| T09 | `publicar`, `conferir`, `despublicar` e `--preview` | `lib/publicar/` | `publicar demo` → URL responde 200 com o hash; `despublicar demo` → não responde; `publicar demo` de novo → volta | `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, zona `genesisinnovation.io` |
| T10 | Preview no workflow de PR | `pr.yml` | Comentário do PR traz link `workers.dev` que abre | T09 |
| T11 | Workflow de deploy com commit de `publicados/` e `relatorios/` | `.github/workflows/deploy.yml`, `CODEOWNERS` | Merge mudando `demo` publica e commita `publicados/demo.json` | T09 |
| T12 | Eventos e comando `metricas` | `lib/metricas.mjs`, `tempo.yml` | Após T11, `fabrica metricas demo` mostra build, avaliação e publicação; `/tempo 10m teste` vira evento | — |
| T13 | Cliente LLM sem SDK: timeout de 120 s, nova tentativa em 429/5xx com espera crescente, contagem de tokens | `lib/rascunho/llm.mjs` | Teste com servidor falso: 429 → tenta de novo; 400 → não tenta | `LLM_API_KEY` (só no aceite real) |
| T14 | `rascunhar`: prompt, validação, reenvio com erros, regras de não-invenção checadas em código | `lib/rascunho/` | Com LLM falso que erra e depois acerta: 2 tentativas; briefing sem WhatsApp → `contato.whatsapp` em `confirmar`; com LLM real, 3 briefings de teste geram JSON válido | `LLM_API_KEY` |
| T15 | Worker de pedidos: formulário, Turnstile, validação, criação de issue | `worker-pedidos/` | `wrangler dev` + POST válido cria issue `pedido`; WhatsApp inválido → 400 | PAT `issues:write`, chaves do Turnstile |
| T16 | Workflow de pedido: issue → rascunho → fotos → build → avaliar → preview → PR com checklist | `.github/workflows/pedido.yml` | Issue de teste vira PR com preview e checklist de `confirmar` | T14, T15 |
| T17 | Ajustes por JSON Patch: comando `ajustar` e workflow | `lib/rascunho/ajustar.mjs`, `ajuste.yml`, issue templates | Issue "trocar horário de sábado" vira PR `agente` que só altera `clientes/demo.json`; pedido de blog → label `humano` | T14 |
| T18 | Monitor e alertas, incluindo pedido parado | `monitor.yml` | Despublicar `demo` à mão → após 2 ciclos abre issue `fora-do-ar` | `ALERTA_WEBHOOK_URL` (opcional) |
| T19 | Avaliação semanal e relatório mensal | `semanal.yml`, `mensal.yml`, `moldes/_relatorio/` | `workflow_dispatch` gera `relatorios/demo/mensal-AAAA-MM.html` | — |
| T20 | Primeiro cliente real ponta a ponta | `clientes/<cliente>.json` | Pedido real → site no ar em `<slug>.genesisinnovation.io`; `fabrica metricas` mostra os minutos humanos gastos | Cliente, contrato (humano) |

### Formato de cada PR

```markdown
## TNN — <nome>

O que mudou: <1 a 3 linhas>

Prova:
<saída do comando de aceite, colada>

Decidido sozinho: <o que foi para DECISOES.md, ou "nada">
```

## 9. Testes, segredos, decisões em aberto e fontes

### Testes obrigatórios (mínimo; o agente acrescenta os que achar)

| Arquivo | Testes |
| --- | --- |
| `test/schema.test.mjs` | `exemplo_do_molde_e_valido`, `chave_desconhecida_e_recusada`, `slug_diferente_do_arquivo_e_recusado`, `whatsapp_sem_ddi_e_recusado`, `whatsapp_com_mascara_e_recusado`, `cor_invalida_e_recusada`, `cor_sem_contraste_com_branco_e_recusada`, `dois_servicos_em_destaque_sao_recusados`, `ativo_com_confirmar_pendente_e_recusado`, `foto_de_origem_desconhecida_sem_licenca_e_recusada`, `erro_nao_repete_dado_do_cliente` |
| `test/build.test.mjs` | `build_repetido_gera_bytes_identicos`, `mudar_o_molde_muda_o_hash`, `mudar_campo_nao_usado_ainda_muda_o_hash`, `variavel_inexistente_no_molde_falha`, `json_invalido_nao_escreve_nada`, `foto_sem_url_bloqueia_o_build`, `html_tem_exatamente_um_h1`, `todo_botao_de_acao_aponta_para_o_whatsapp_do_cliente`, `secao_de_depoimentos_some_quando_vazia`, `preco_em_centavos_sai_formatado_em_reais` |
| `test/avaliador.test.mjs` | `site_do_exemplo_passa_nas_regras_duras`, `site_sem_whatsapp_na_primeira_tela_reprova`, `imagem_quebrada_reprova`, `hash_divergente_reprova`, `rolagem_horizontal_no_celular_reprova`, `lcp_alto_so_avisa` |
| `test/publicar.test.mjs` | `publicar_sem_relatorio_aprovado_e_recusado`, `publicar_com_confirmar_pendente_e_recusado`, `conferencia_com_hash_errado_nao_grava_registro`, `despublicar_arquiva_o_registro` (com `wrangler` e `fetch` falsos) |
| `test/rascunho.test.mjs` | `resposta_invalida_volta_com_os_erros`, `desiste_apos_tres_tentativas`, `whatsapp_ausente_no_briefing_vai_para_confirmar`, `depoimento_inventado_e_removido`, `ajuste_que_toca_fora_do_schema_pede_humano`, `ajuste_e_aplicado_como_json_patch` |
| `test/metricas.test.mjs` | `tempo_pedido_ate_publicado_usa_mediana`, `minutos_humanos_somam_por_cliente`, `linha_corrompida_no_jsonl_e_ignorada_e_reportada` |

### Segredos

Nenhum segredo em arquivo do repositório. Todos como GitHub Actions secrets (ou secrets do Worker), lidos por variável de ambiente.

| Nome | Usado por | Permissão mínima |
| --- | --- | --- |
| `CLOUDFLARE_API_TOKEN` | `publicar`, `despublicar`, workflows | Workers Scripts: Edit; Workers Routes: Edit; Zone `genesisinnovation.io`: DNS Edit |
| `CLOUDFLARE_ACCOUNT_ID` | idem | — |
| `PEXELS_API_KEY`, `UNSPLASH_ACCESS_KEY` | `fotos` | Chave de API gratuita |
| `LLM_API_KEY` (+ `LLM_BASE_URL`, `LLM_MODEL` como variáveis) | `rascunhar`, `ajustar` | Chave do provedor |
| `GITHUB_TOKEN_PEDIDOS` | Worker de pedidos | Fine-grained, só este repo, só `issues: write` |
| `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET` | Worker de pedidos | — |
| `ALERTA_WEBHOOK_URL` | monitor, pedidos parados | Opcional |

### Decisões humanas em aberto

O agente para e pergunta (todas juntas, na T01) se estas não estiverem respondidas em `DECISOES.md`:

- [ ] Nicho do primeiro molde (padrão: serviços locais)
- [ ] Nome e dono do repositório novo (conta pessoal ou organização Genesis)
- [ ] Confirmar que `genesisinnovation.io` está na conta Cloudflare e pode receber subdomínios de cliente
- [ ] Provedor de LLM (padrão: NVIDIA NIM gratuito; alternativa: Claude ou modelo local na T4)
- [ ] Preço de implantação e mensalidade (entra no texto do formulário e no contrato)
- [ ] Texto de LGPD e de crédito "Feito pela Genesis"

### Fontes para copiar do monorepo

| De (`thiagopatzdorf/fabrica-de-sites`) | Para | O que adaptar |
| --- | --- | --- |
| `apps/sites/build.mjs` | `lib/build.mjs` | Ler de `clientes/`, validar antes, hash, escrita atômica, sem chamada de rede |
| `apps/sites/resolve-image.mjs` | `lib/imagens.mjs` | Trocar o subprocesso do cofre por variável de ambiente; falhar alto quando não achar |
| `apps/sites/templates/servico-fullbleed.liquid` | `moldes/servico-local/index.liquid` | Tudo da seção 4 |
| `apps/sites/templates/partials/whatsapp-icon.liquid` | `moldes/servico-local/partials/` | Nada |
| `apps/sites/templates/vendas-calma.liquid` (linhas do JSON-LD e do `wa-float`) | trecho do molde | Trocar `ContactPoint` por `LocalBusiness` |
| `apps/sites/data/coliseu.json` | base do `exemplo.json` | Converter para o schema da seção 3 |
| `apps/sites/engine/heuristicas.mjs` | `lib/avaliador/heuristicas.mjs` | Acrescentar medidas de `wa.me` e `fabrica-build` |
| `apps/sites/engine/rede.mjs` | `lib/avaliador/rede.mjs` | Nada (trata Chromium atrás de proxy) |
| `apps/sites/bin/avaliar.mjs` | `lib/avaliador/avaliar.mjs` | Tirar o placar; 3 corridas de Lighthouse com mediana |
| `apps/sites/geracao_site.py` | `lib/rascunho/*.mjs` | Portar para Node; manter `thinking: false` e o "exemplo como forma exata" |
| `apps/sites/templates_jinja/pedir.html` | `worker-pedidos/public/pedir.html` | Campos da seção 7.3, Turnstile |
| `lighthouserc.json` | config do avaliador | Mesmos limites |
| `apps/factory/.githooks/commit-msg` | `.githooks/commit-msg` | Nada |
| `packages/fabrica-sites/schema/construcao.ts` | referência de estilo | Como não vazar dado do cliente em mensagem de erro |
