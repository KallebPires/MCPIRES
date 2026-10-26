# mcpires

Servidor MCP pessoal em Python (SDK oficial `mcp` 2.x, classe `MCPServer`), acessível
por HTTPS (streamable HTTP) para usar como *custom connector* no claude.ai e no Claude Code.

## O que tem

| Ferramenta | O que faz |
|---|---|
| `executar` | roda `bash -c` com pasta, tempo-limite (máx. 900 s, mata o grupo de processos), saída cortada em ~60 kB mantendo o fim; `segredos=[...]` vira variável de ambiente |
| `ler_arquivo` / `escrever_arquivo` / `apagar_arquivo` / `listar_pasta` | arquivos; ler com `inicio`/`quantidade`; apagar manda para a lixeira (dá pra recuperar) |
| `saude` | CPU, carga, memória, discos, uptime e serviços (`systemctl is-active`) |
| `ociosidade` | p95 de CPU e memória dos últimos 7 dias contra a linha de recolhimento da Oracle Always Free |
| `segredos` | lista **só os nomes** do cofre |
| `area_criar` / `area_derrubar` / `area_listar` | áreas isoladas com `git worktree`; derrubar só depois de `git bundle verify` |
| `limpeza` | **mede** o que dá pra apagar sem perder nada (não apaga) |
| `memoria_buscar` / `memoria_sessao` | busca texto (com `desde`/`ate`) nas sessões do Claude Code em `~/.claude/projects` |
| `github_prs` / `github_ci` | PRs e CI (check-runs + statuses) |
| `github_merge` / `github_reverter_pr` | merge e a inversa (PR de reversão) — só com `confirmar=True` |
| `github_issues` / `github_issue_ler` / `github_issue_criar` / `github_issue_fechar` | issues; criar e fechar só com `confirmar=True` |
| `cloudflare_inventario` | zonas (com plano), Workers, domínios de Workers, Pages |
| `cloudflare_dns_listar` / `cloudflare_dns_salvar` / `cloudflare_dns_apagar` | DNS; salvar e apagar só com `confirmar=True` (apagar devolve o registro para recriar) |
| `cloudflare_publicar` / `cloudflare_despublicar` | site estático (pasta com `index.html`, até 2 MB) ou Worker `.js` num subdomínio, via Worker + domínio próprio do Worker |
| `cloudflare_cache_limpar` | por URL ou tudo, com `confirmar=True` |
| `cloudflare_erros` / `cloudflare_uso` | erros por Worker e 5xx por rota; uso contra o plano real da conta (grátis: 100 mil/dia; Workers Paid: 10 mi/mês e projeção de excedente) |
| `cloudflare_rest` | REST genérico: GET livre, escrita com `confirmar=True`, rotas de cobrança bloqueadas |
| `terraform_plan` / `terraform_apply` | plan sempre; apply só do plano salvo (< 1 h) e com `confirmar=True`; `destruir=True` é a inversa |
| `sc_sites` / `sc_estado` / `sc_inspecionar` | Search Console: propriedades, cliques/impressões/posição, páginas top, sitemaps, inspeção de URL |
| `sc_sitemap_enviar` / `sc_sitemap_remover` | sitemaps, com `confirmar=True` |
| `sc_verificar_dominio` / `sc_remover_site` | verifica domínio novo (cria o TXT na Cloudflare) e adiciona a propriedade |
| `meta_posts` / `meta_publicar` / `meta_apagar` | posts do Facebook e Instagram; publicar e apagar com `confirmar=True` |
| `meta_reel` | Reel no Instagram a partir de vídeo em URL (espera processar; retoma pelo `container`) |
| `meta_insights` / `meta_catalogo` / `meta_catalogo_atualizar` | métricas diárias; catálogo com atualização em lote que devolve o "antes" |
| `navegador_abrir` / `navegador_screenshot` | Chromium headless: texto da página (ou de um seletor) e PNG da página inteira |
| `navegador_login` / `navegador_sessoes` / `navegador_sair` | login por formulário com credencial do cofre; sessão reaproveitável (cookies 0600) |
| `tel_buscar` / `tel_numeros` / `tel_regulatorio` | Twilio: números disponíveis com preço, números da conta, exigências do país |
| `tel_comprar` / `tel_configurar` / `tel_soltar` | comprar fica **travado** (custa); configurar webhooks e soltar com `confirmar=True` |
| `loja_info` / `loja_produtos` / `loja_pedidos` | Nuvemshop e Shopify no mesmo formato |
| `loja_aplicar` / `loja_desfazer` / `loja_snapshots` | mudança em lote com snapshot antes; desfazer volta exatamente os valores antigos |
| `eventos_buscar` / `evento_detalhes` | Ticketmaster: eventos, faixas de preço e link de ingressos |
| `quadro_criar` / `quadro_mover` / `quadro_editar` / `quadro_listar` / `quadro_apagar` | quadro de tarefas local (SQLite) com histórico de movimentos |
| `ollama_modelos` / `ollama_disparar` / `ollama_status` / `ollama_tarefas` / `ollama_cancelar` | tarefas em segundo plano num Ollama seu |

### Custo zero (travas no código)

- Cloudflare: o túnel e o DNS são grátis em qualquer plano; `cloudflare_uso` lê o plano real da
  conta e mostra o custo (na conta paga, excedente é cobrado). `cloudflare_rest` recusa escrita em assinaturas, billing, registro de
  domínio, balanceador, Argo, R2, Stream etc., mesmo com `confirmar=True`. `cloudflare_uso` acusa
  zona fora do plano grátis. Sites viram um Worker único (sem R2, sem wrangler).
- Terraform: o apply lê o plano em JSON e recusa criar/alterar recurso fora da lista grátis
  (`cloudflare_`, `random_`, `null_`, `local_`, `time_`, `terraform_data`, `tls_`) ou de tipo
  sabidamente pago (balanceador, Argo, registro de domínio, R2, assinatura de plano...). Apagar
  sempre pode. State local, sem backend pago.
- Telefonia: buscar, listar, configurar e soltar não custam; `tel_comprar` é recusado até
  `telefonia.permitir_gasto = true` **e** o preço mensal caber em `teto_mensal_usd`.
- Search Console, Meta, Ticketmaster: APIs grátis (nada de anúncio). Navegador, quadro e Ollama
  rodam na sua máquina.

## Regras de segurança (como estão implementadas)

- **Token**: `Authorization: Bearer <token>` **ou** na URL `/mcp/<token>/` (o claude.ai não manda
  cabeçalho fixo). Vários tokens com nome; no disco fica só o SHA-256; conferência com
  `hmac.compare_digest` percorrendo todos os tokens. O portão apaga o token do caminho e o
  cabeçalho antes de chegar ao SDK; log de acesso do uvicorn desligado; log de acesso do Caddy
  descartado; a auditoria grava só o **nome** do token.
- **/healthz** público. Fora de `/mcp` tudo é 404 (inclusive `/.well-known/*`, para o claude.ai
  não tentar OAuth).
- **Botão de desligar**: `mcpires desligar` cria o arquivo de trava e tudo (inclusive `/healthz`
  e quem tem token) responde 503. `mcpires ligar` remove. Não existe ferramenta MCP para isso.
- **Auditoria** em `~/.mcpires/auditoria.jsonl`: data, ferramenta, nome do token, duração,
  ok/erro e argumentos resumidos (campos tipo token/senha/chave omitidos, `conteudo` vira
  `[N bytes]`, textos longos cortados, valores do cofre mascarados).
- **Fora da máquina só com `confirmar=True`**; sem isso a ferramenta devolve `{"executado": false, "faria": ...}`.
- **Cofre**: nenhuma ferramenta devolve valor de segredo. Arquivos do cofre e de tokens são
  bloqueados para `ler_arquivo`/`escrever_arquivo`/`listar_pasta`, e qualquer valor do cofre
  que apareça numa saída (`executar`, `ler_arquivo`, `memoria_*`, log) vira `***`.
- **Toda criação tem inversa**: área criar/derrubar, merge/reverter, issue criar/fechar,
  escrever/apagar arquivo, token criar/revogar, segredo gravar/remover, ligar/desligar,
  instalar/desinstalar.

## Rodar local (desenvolvimento)

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -q                      # todos os testes (HTTP externo simulado)

export MCPIRES_HOME=/tmp/mcpires-dev
.venv/bin/mcpires token criar dev        # mostra o token uma vez
.venv/bin/mcpires servir                 # http://127.0.0.1:8765
curl localhost:8765/healthz
```

## Configuração

Um arquivo (`~/.mcpires/config.toml`, modelo em [`config.exemplo.toml`](config.exemplo.toml)) +
variáveis de ambiente. Qualquer chave pode ser sobreposta com `MCPIRES__SECAO__CHAVE=valor`
(valor em JSON quando der): `MCPIRES__SERVIDOR__PORTA=9000`,
`MCPIRES__MAQUINA__SERVICOS='["caddy","mcpires"]'`. `MCPIRES_HOME` muda a pasta de estado e
`MCPIRES_CONFIG` aponta outro arquivo. Nenhum domínio, projeto ou conta está no código.

> **O que você precisa fazer (contas, tokens, ids):** [`docs/CHECKLIST.md`](docs/CHECKLIST.md).

## Subir do zero a custo R$ 0 (Oracle Always Free + Cloudflare Tunnel)

Custo: **R$ 0/mês**. A máquina é a A1 grátis da Oracle (ARM, 4 núcleos, 24 GB), o HTTPS vem
do Cloudflare Tunnel (grátis, sem porta aberta, sem IP fixo, sem Caddy) e o domínio é um
subdomínio de um domínio que você já tem na Cloudflare.

**Ociosidade**: a Oracle recolhe instância grátis quando, em 7 dias, CPU (p95), rede e memória
ficam **todas** abaixo de 20%. O serviço `mcpires-lastro` segura só a memória que falta para
o uso ficar em 25% (encolhe sozinho quando algo de verdade usa a RAM, roda com prioridade
mínima e é o primeiro que o kernel mata se faltar memória). A ferramenta `ociosidade` mostra
o p95 dos últimos 7 dias contra a linha. A Oracle já mudou essa linha (10% → 15% → 20%): se
mudar de novo, ajuste `[lastro] alvo_pct` e `limite_pct`.

1. **Conta Oracle**: crie em cloud.oracle.com (pede cartão só para verificar; mantenha a
   conta como *Free Tier*). A **região principal não muda depois** e a A1 só existe nela:
   escolha pensando em vaga: São Paulo vive sem A1; Vinhedo é a outra região no Brasil.
2. **VM**: Compute → Instances → Create. Imagem **Ubuntu 24.04 (aarch64)**, shape
   **VM.Standard.A1.Flex** com **4 OCPU e 24 GB**, disco de boot 50 GB (o grátis total é 200 GB).
   Em *Oracle Cloud Agent*, deixe **Compute Instance Monitoring** ligado (é por ele que a
   Oracle enxerga a memória). Não precisa abrir porta nenhuma além do SSH.
   Se der *Out of host capacity*, tente outro *availability domain* ou outro horário.
3. **Túnel**: se a zona tiver uma regra de redirecionamento que pega "todas as requisições",
   restrinja aos hosts que ela deve redirecionar antes de criar o subdomínio, senão o caminho
   com o token é redirecionado junto. Depois, no painel da Cloudflare, Zero Trust → Networks → Tunnels → Create tunnel
   (cloudflared). Copie o **token** do comando de instalação. Em *Public Hostname*, aponte
   `mcp.seudominio.com` para `http://localhost:8765`.
4. **Código e instalação** (na VM, por SSH):
   ```bash
   git clone https://github.com/<voce>/<este-repo>.git ~/mcpires && cd ~/mcpires
   sudo ./deploy/instalar.sh --usuario "$USER" --dominio mcp.seudominio.com --lastro --terraform
   # cola o token do túnel quando pedir (não aparece na tela)
   ```
5. **Token e segredos** (como você, não root):
   ```bash
   mcpires token criar claude-ai          # anote: aparece uma vez só
   mcpires token criar notebook           # um por cliente/dispositivo
   mcpires segredo gravar GITHUB_TOKEN    # cola o token fine-grained (não aparece na tela)
   mcpires segredo gravar CLOUDFLARE_API_TOKEN
   ```
   O token da Cloudflare (My Profile → API Tokens → Create Token → Custom) precisa de:
   Zone:Read, DNS:Edit, Zone Analytics:Read, Cache Purge:Purge, Account Analytics:Read,
   Workers Scripts:Edit, Workers Routes:Edit, Pages:Read, Billing:Read. Para o Terraform: `sudo apt install terraform`
   (repositório da HashiCorp) ou o binário oficial.
   Ajuste `~/.mcpires/config.toml` (`[areas.repos]`, `[github] repo_padrao`, `[cloudflare] conta`,
   `[terraform.projetos]`,
   `servicos = ["mcpires", "mcpires-lastro", "cloudflared"]`) e `sudo systemctl restart mcpires`.
6. **Conferir**: `curl https://mcp.seudominio.com/healthz` → `{"status": "ok", ...}`.
   Depois de algumas horas, a ferramenta `ociosidade` deve dar `status: ok`.
7. **claude.ai**: Settings → Connectors → *Add custom connector* → URL
   `https://mcp.seudominio.com/mcp/<token-claude-ai>/` (sem OAuth).
8. **Claude Code**:
   ```bash
   claude mcp add --transport http mcpires https://mcp.seudominio.com/mcp \
     --header "Authorization: Bearer <token-notebook>"
   ```

Num **PC comum** (Linux) é o mesmo comando sem `--lastro`. Numa VPS com IP público e portas
80/443 abertas dá para usar Caddy no lugar do túnel: `--modo caddy` (DNS tipo `A` apontando
para a VM).

**Sobre o token na URL**: com o túnel, a Cloudflare termina o HTTPS e enxerga a URL. Os logs
locais (uvicorn, cloudflared em nível info, auditoria) não gravam o token.

### Operação

- Desligar tudo agora: `mcpires desligar` (religar: `mcpires ligar`). Vale também via SSH do celular.
- Revogar um dispositivo: `mcpires token revogar notebook`.
- Ver o que foi feito: `tail -f ~/.mcpires/auditoria.jsonl | jq .`
- Logs do serviço: `journalctl -u mcpires -f` (o token não aparece: o log de acesso está desligado).
- Lastro: `systemctl status mcpires-lastro`; amostras em `~/.mcpires/amostras.jsonl` (8 dias).
- Só no modo Caddy, endurecimento extra: em erro de upstream o log de erro do Caddy pode incluir a URI.
  Para cortar isso, ponha nas opções globais do `/etc/caddy/Caddyfile`:
  `{ log default { exclude http.log.error } }`.
- Desinstalar: `sudo /opt/mcpires/deploy/desinstalar.sh` (mantém `~/.mcpires`; `--apagar-dados --usuario EU` apaga).

### Cofre com sops + age (opcional, em vez de arquivos 0600)

```bash
sudo apt install age && # instale o sops (binário em github.com/getsops/sops/releases)
age-keygen -o ~/.config/sops/age/keys.txt          # guarde um backup dessa chave fora da VM
```
No `config.toml`: `[cofre] tipo = "sops"` e `age_destinatario = "age1..."` (a linha
`public key` do keygen). O texto claro só passa por stdin/stdout do sops, nunca por argumento.

## Estrutura

```
mcpires/
  config.py      config.toml + env
  acesso.py      tokens com nome (hash, tempo constante)
  cofre.py       segredos (arquivos | sops), máscara de valores
  auditoria.py   JSONL
  portao.py      ASGI na frente do SDK: trava, /healthz, token, reescrita do caminho
  servidor.py    MCPServer + middleware de auditoria + app final
  lastro.py      memória mínima + amostras para a Oracle Always Free
  cli.py         mcpires servir|lastro|ligar|desligar|estado|token|segredo
  google.py      token Google (JWT RS256) a partir da conta de serviço do cofre
  ferramentas/   maquina, ociosidade, areas, memoria, github, cloudflare, terraform,
                 searchconsole, meta, navegador, telefonia, loja, eventos, quadro, ollama
deploy/          mcpires.service, mcpires-lastro.service, mcpires.caddy, instalar.sh, desinstalar.sh
tests/           pytest (HTTP externo simulado com MockTransport)
```
