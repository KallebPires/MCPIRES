# mcpires

Servidor MCP pessoal em Python (SDK oficial `mcp` 2.x, classe `MCPServer`), acessível
por HTTPS (streamable HTTP) para usar como *custom connector* no claude.ai e no Claude Code.

## O que tem (Fase 1)

| Ferramenta | O que faz |
|---|---|
| `executar` | roda `bash -c` com pasta, tempo-limite (máx. 900 s, mata o grupo de processos), saída cortada em ~60 kB mantendo o fim; `segredos=[...]` vira variável de ambiente |
| `ler_arquivo` / `escrever_arquivo` / `apagar_arquivo` / `listar_pasta` | arquivos; ler com `inicio`/`quantidade`; apagar manda para a lixeira (dá pra recuperar) |
| `saude` | CPU, carga, memória, discos, uptime e serviços (`systemctl is-active`) |
| `segredos` | lista **só os nomes** do cofre |
| `area_criar` / `area_derrubar` / `area_listar` | áreas isoladas com `git worktree`; derrubar só depois de `git bundle verify` |
| `limpeza` | **mede** o que dá pra apagar sem perder nada (não apaga) |
| `memoria_buscar` / `memoria_sessao` | busca texto (com `desde`/`ate`) nas sessões do Claude Code em `~/.claude/projects` |
| `github_prs` / `github_ci` | PRs e CI (check-runs + statuses) |
| `github_merge` / `github_reverter_pr` | merge e a inversa (PR de reversão) — só com `confirmar=True` |
| `github_issues` / `github_issue_ler` / `github_issue_criar` / `github_issue_fechar` | issues; criar e fechar só com `confirmar=True` |
| `agente_despachar` | cria issue `agente`: o Claude Code trabalha nela no GitHub Actions e devolve PR (só com `confirmar=True`) |
| `site_pedir` | cria issue `pedido-site`: a Fábrica gera, avalia e abre PR com o site (só com `confirmar=True`) |
| `quadro` | issues de agente/pedido-site/humano, últimas execuções dos workflows e PRs abertos |
| `factory_preparar` | cria as etiquetas que a factory usa e confere se o segredo do Claude existe |
| `fabrica` | roda a CLI da Fábrica de Sites local (`validar`, `build`, `avaliar`, `novo`, `fotos`, `briefing`) |
| `factory_metricas` | painel medido no GitHub: horas do pedido ao PR, sites e ajustes entregues, minutos de Actions (teto grátis 2.000/mês) e minutos humanos (`/tempo 25m motivo`) |
| `navegar` | captura de tela de uma URL, devolvida como imagem (usa o navegador da fábrica) |
| `cloudflare_inventario` / `cloudflare_dns` / `cloudflare_cache` / `cloudflare_rest` | zonas e Workers; DNS listar/criar/apagar; limpar cache; API v4 direta (escrita só com `confirmar=True`) |
| `search_console_sites` / `_estado` / `_inspecionar` / `_sitemap` | Google Search Console por conta de serviço: desempenho, indexação de uma URL, sitemaps (enviar/apagar com `confirmar=True`) |
| `meta_posts` / `meta_insights` | Instagram profissional: listar, publicar imagem (sem inversa pela API, exige `confirmar=True`) e métricas de um post |
| `whatsapp_instancias` / `whatsapp_conectar` | números na Evolution API: listar, estado, criar/apagar, QR ou código de pareamento, desconectar (mudanças com `confirmar=True`) |
| `whatsapp_enviar` / `whatsapp_apagar_mensagem` | texto ou mídia (https) para número ou grupo; a inversa apaga para todos pela id devolvida (as duas com `confirmar=True`) |
| `whatsapp_conversas` / `whatsapp_mensagens` / `whatsapp_grupos` / `whatsapp_verificar` | leitura: conversas recentes, histórico de uma conversa, grupos, quais números têm WhatsApp |

## A factory sem máquina (custo zero)

A execução dos agentes não roda nesta máquina: roda no GitHub Actions, com o Claude Code da
assinatura. O MCP só cria as issues que acordam os workflows e lê o estado.

| Workflow | Disparo | Faz |
|---|---|---|
| `agente.yml` | issue com etiqueta `agente` ou comentário `@claude` | Claude Code trabalha numa branch e responde na issue |
| `pedido-site.yml` | issue `pedido-site` (formulário ou `site_pedir`) | slug por regra → Claude preenche só o JSON → validar/build/avaliar → PR com relatório |
| `fabrica.yml` / `mcpires.yml` | PR | CI grátis |

Para ligar (uma vez):

1. No seu computador: `claude setup-token` e salve o resultado como segredo
   `CLAUDE_CODE_OAUTH_TOKEN` em Settings → Secrets and variables → Actions.
2. Settings → Actions → General → marque *Allow GitHub Actions to create and approve pull requests*.
3. Instale o app do Claude no repositório (`/install-github-app` no Claude Code, ou
   github.com/apps/claude).
4. Crie as etiquetas: `factory_preparar(confirmar=True)` pelo MCP, ou à mão (`agente`, `pedido-site`, `humano`).
5. Os workflows rodam a partir da `main`: o PR desta branch precisa estar mergeado.

### Segredos das integrações (todos opcionais)

| Segredo no cofre | Para | Como obter |
|---|---|---|
| `CLOUDFLARE_API_TOKEN` (+ `cloudflare.conta`) | `cloudflare_*` | Cloudflare → My Profile → API Tokens (Zone DNS Edit, Cache Purge, Workers Scripts Read) |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | `search_console_*` | Google Cloud → conta de serviço → chave JSON; adicione o e-mail dela como usuário no Search Console |
| `META_ACCESS_TOKEN` (+ `meta.ig_usuario`) | `meta_*` | Meta for Developers → token de longa duração com `instagram_basic`, `instagram_content_publish`, `instagram_manage_insights` |
| `EVOLUTION_API_KEY` (+ `whatsapp.instancia`) | `whatsapp_*` | gerado e gravado sozinho por `deploy/evolution/instalar.sh --aplicar` (veja abaixo) |

### WhatsApp (Evolution API na mesma VM)

Mesmo motor que a Genesis roda em produção (Evolution API v2.3.6, Baileys, pareamento por QR).
Precisa de Docker na VM; rode como o usuário do serviço mcpires, não root:

```bash
deploy/evolution/instalar.sh            # seco: valida o compose
deploy/evolution/instalar.sh --aplicar  # sobe em 127.0.0.1:8080 e grava EVOLUTION_API_KEY no cofre
```

Em `~/.mcpires/config.toml`: `[whatsapp] instancia = "kalleb"`, reinicie o mcpires e, pelo Claude:
`whatsapp_instancias acao="criar" confirmar=True` → `whatsapp_conectar` (escaneie o QR em WhatsApp →
Aparelhos conectados) → `whatsapp_instancias acao="estado"` até `open`.
Inversa: `deploy/evolution/desinstalar.sh` (sessões e histórico ficam; `--apagar-volumes` apaga).

Aviso de negócio: Baileys é cliente **não oficial** do WhatsApp Web. Número usado para disparo em
massa pode ser banido. Para número de cliente pagante, a alternativa oficial é a Cloud API da Meta.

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

## Subir tudo de graça (Oracle Always Free + DuckDNS), um comando

Custo: R$0/mês. Faz Docker, Node + navegador, mcpires + Caddy (HTTPS), Evolution (WhatsApp),
DuckDNS (domínio grátis que segue o IP) e a reserva de RAM contra o recolhimento por ociosidade.

**Regras da conta (não negociáveis):**
- O cadastro pede cartão (verificação de identidade; pode aparecer uma pré-autorização que volta).
  **Nunca** clique em *Upgrade* / *Pay As You Go*: sem isso a Oracle não cobra.
- Nos 30 dias de trial, os créditos deixam criar recurso pago: não crie nada sem o selo
  **"Always Free-eligible"**.
- Crie um **Budget** com alerta a partir de R$ 1.
- A1 no total: **2 OCPU / 12 GB** (o limite caiu pela metade em jun/2026; tutorial com 4/24 está
  velho e passar do limite faz a Oracle apagar as A1). Na **home region**.

**Passos:**
1. Oracle: VM **Ubuntu 24.04 (aarch64), shape VM.Standard.A1.Flex, 2 OCPU / 12 GB, disco 50 GB**,
   VCN com subnet pública. "Out of capacity": outro Availability Domain ou outro horário.
   Na **Security List** da VCN, libere entrada **TCP 80 e 443** (o script abre o iptables da VM;
   são dois lugares). Na aba *Oracle Cloud Agent* da instância, ligue o plugin
   **Compute Instance Monitoring** (sem ele o painel não mostra Memory Utilization).
2. duckdns.org: crie um subdomínio (ex.: `meumcp`) e copie o token.
3. GitHub: token fine-grained só com *Contents: Read* neste repo.
4. Na VM:
   ```bash
   export DUCKDNS_SUBDOMINIO=meumcp DUCKDNS_TOKEN=... GITHUB_TOKEN_LEITURA=...
   curl -fsSL -H "Authorization: Bearer $GITHUB_TOKEN_LEITURA" \
     https://raw.githubusercontent.com/KallebPires/MCPIRES/main/deploy/vm-gratis.sh | sudo -E bash
   ```
   (`... | sudo -E bash -s -- --seco` mostra o plano sem mudar nada.) O fim imprime os passos que são
   seus: token do claude.ai, `GITHUB_TOKEN` com escrita e o QR do WhatsApp.
5. Conferir: `sudo ~/mcpires/deploy/vm-gratis-conferir.sh` (sai com o número de falhas). Rode de
   novo logo depois de `sudo reboot`: ele mede em quantos segundos cada serviço voltou.

**Pronto =** o conferir sem falhas (shape A1 2/12, serviços ativos e no boot, `/healthz` 200,
`/mcp` recusa sem token, token errado e revogado, token válido lista as ferramentas, token em
nenhum log, só 22/80/443 fora do loopback, memória ≥ 25%, volta em ≤ 2 min após reboot) **e** a
lista manual que ele imprime: `/healthz` pelo celular no 4G, `nmap` de fora, e após 48 h Memory
Utilization > 25% e Cost Analysis em R$ 0.

**Ociosidade:** a Oracle recolhe uma A1 Always Free se CPU (p95), rede **e** memória ficarem
**todas** abaixo de 20% por 7 dias. O serviço `reserva-ram` segura 3,5 GB (~30%) parados, sem CPU
(`RESERVA_RAM_MB=2000` para menos; `0` desliga). Sem stress de CPU e sem runner do GitHub na VM
(seria código de terceiros na máquina dos segredos). Plano B: VM nova + o mesmo comando (~15 min).

Inversa: `sudo ~/mcpires/deploy/vm-gratis-desfazer.sh [--apagar-dados]`.

## Subir numa VM do zero até conectar no claude.ai

Testado para Debian 12 / Ubuntu 22.04+ (Python 3.11+). Exemplo com uma VM pequena
(1 vCPU, 1–2 GB basta).

1. **VM e firewall**: crie a VM com IP público fixo e libere as portas **80 e 443** (o Caddy
   usa a 80 para emitir o certificado). A porta 8765 **não** deve ficar aberta: o mcpires só
   escuta em 127.0.0.1.
2. **DNS**: crie um registro `A` (ex.: `mcp.seudominio.com`) apontando para o IP da VM.
   Espere resolver: `dig +short mcp.seudominio.com`.
3. **Código** (na VM, com seu usuário):
   ```bash
   git clone https://github.com/<voce>/<este-repo>.git ~/mcpires && cd ~/mcpires
   ```
4. **Instalar** (Caddy, venv em `/opt/mcpires`, serviço systemd rodando como você, bloco do Caddy):
   ```bash
   sudo ./deploy/instalar.sh --usuario "$USER" --dominio mcp.seudominio.com
   ```
5. **Token e segredos** (como você, não root):
   ```bash
   mcpires token criar claude-ai          # anote: aparece uma vez só
   mcpires token criar notebook           # um por cliente/dispositivo
   mcpires segredo gravar GITHUB_TOKEN    # cola o token fine-grained (não aparece na tela)
   ```
   Ajuste `~/.mcpires/config.toml` (`[areas.repos]`, `[github] repo_padrao`, `servicos`) e
   `sudo systemctl restart mcpires`.
6. **Conferir**: `curl https://mcp.seudominio.com/healthz` → `{"status": "ok", ...}`.
7. **claude.ai**: Settings → Connectors → *Add custom connector* → URL
   `https://mcp.seudominio.com/mcp/<token-claude-ai>/` (sem OAuth).
8. **Claude Code**:
   ```bash
   claude mcp add --transport http mcpires https://mcp.seudominio.com/mcp \
     --header "Authorization: Bearer <token-notebook>"
   ```

### Operação

- Desligar tudo agora: `mcpires desligar` (religar: `mcpires ligar`). Vale também via SSH do celular.
- Revogar um dispositivo: `mcpires token revogar notebook`.
- Ver o que foi feito: `tail -f ~/.mcpires/auditoria.jsonl | jq .`
- Logs do serviço: `journalctl -u mcpires -f` (o token não aparece: o log de acesso está desligado).
- Endurecimento extra do Caddy: em erro de upstream o log de erro do Caddy pode incluir a URI.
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
  cli.py         mcpires servir|ligar|desligar|estado|token|segredo
  ferramentas/   maquina, areas, memoria, github, cloudflare, meta, whatsapp, ...
deploy/          mcpires.service, mcpires.caddy, instalar.sh, desinstalar.sh
  evolution/     compose.yml, instalar.sh, desinstalar.sh (WhatsApp)
tests/           pytest (HTTP externo simulado com MockTransport)
```
