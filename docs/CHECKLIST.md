# O que você precisa fazer

Tudo aqui é **grátis**. Cada passo termina com um **teste**: uma ferramenta para chamar
no claude.ai (ou um comando) que mostra que funcionou. Faça na ordem: os blocos 1 e 2
põem o servidor no ar; os blocos 3 e 4 você faz quando for usar.

Regra para todo segredo: grave com `mcpires segredo gravar NOME` na VM. Ele pede o
valor sem mostrar na tela. Nunca cole token em chat, e-mail ou arquivo do repositório.

---

## Bloco 1 — Servidor no ar (≈ 1 h)

### 1.1 Domínio: `mcp.genesisinnovation.com.br`
O `genesisinnovation.com.br` é seu (Registro.br) e já está na Cloudflare, sem nenhum
subdomínio em uso. Hoje ele redireciona tudo para o `.io`.
- [x] **Feito em 26/10/2026** (regra na versão 2; o apex e o www continuam com 301 para o `.io`,
      conferido com curl antes e depois). Antes de criar o túnel, restringir a regra de redirecionamento da zona
      (Rules → Redirect Rules → "genesisinnovation.com.br -> .io") de "todas as requisições"
      para só estes hosts:
      `(http.host in {"genesisinnovation.com.br" "www.genesisinnovation.com.br"})`.
      Sem isso, `mcp.genesisinnovation.com.br/mcp/<token>/` seria redirecionado para o `.io`
      **levando o token no caminho**. O redirecionamento de hoje continua igual.
- **Teste:** `curl -sI https://genesisinnovation.com.br` ainda dá `301` para o `.io`.

### 1.2 Conta Oracle Cloud (Always Free)
- [ ] Criar conta em cloud.oracle.com. Ela pede cartão só para verificar; **não** converta
      para pagamento por uso.
- [ ] **Escolher a região principal com cuidado** (não muda depois, e a máquina ARM grátis
      só existe nela). São Paulo vive sem vaga de ARM; Vinhedo é a outra no Brasil.
- [ ] Compute → Instances → Create instance:
  - imagem **Ubuntu 24.04** (aarch64);
  - shape **VM.Standard.A1.Flex**, **4 OCPU, 24 GB**;
  - disco de boot **50 GB**;
  - em *Oracle Cloud Agent*, **Compute Instance Monitoring ligado**;
  - adicionar sua chave SSH pública.
- [ ] Se aparecer *Out of host capacity*: tentar outro *availability domain* ou outro horário.
- **Teste:** `ssh ubuntu@<ip-da-vm>` entra.

### 1.3 Cloudflare Tunnel
- [ ] Painel da Cloudflare → Zero Trust → Networks → Tunnels → **Create a tunnel** (cloudflared).
- [ ] Copiar o **token** que aparece no comando de instalação (a parte longa depois de `install`).
- [ ] Em **Public Hostname**: `mcp.genesisinnovation.com.br` → serviço `http://localhost:8765`.

### 1.4 Instalar o mcpires na VM
```bash
git clone -b claude/mcp-server-python-qv5mv7 https://github.com/kallebpires/mcpires.git ~/mcpires
cd ~/mcpires      # (depois que esse branch for para a main, clone sem o -b)
sudo ./deploy/instalar.sh --usuario "$USER" --dominio mcp.genesisinnovation.com.br --lastro --terraform
# cola o token do túnel quando pedir
```
- **Teste:** `curl https://mcp.genesisinnovation.com.br/healthz` → `{"status": "ok", ...}`

### 1.5 Conectar no claude.ai e no Claude Code
```bash
mcpires token criar claude-ai      # anote: aparece uma vez só
mcpires token criar notebook
```
- [ ] claude.ai → Settings → Connectors → **Add custom connector** →
      URL `https://mcp.genesisinnovation.com.br/mcp/<token-claude-ai>/`
- [ ] No seu computador:
      `claude mcp add --transport http mcpires https://mcp.genesisinnovation.com.br/mcp --header "Authorization: Bearer <token-notebook>"`
- **Teste:** no claude.ai, peça "rode a ferramenta saude". Depois de ~1 dia, peça
  "rode ociosidade" → `status: ok`.

---

## Bloco 2 — GitHub e Cloudflare (≈ 15 min)

### 2.1 GitHub (token fine-grained)
- [ ] github.com → Settings → Developer settings → **Fine-grained tokens** → Generate.
  - **Repository access:** só os repositórios que o MCP deve tocar.
  - **Permissões:**
    - Contents: Read and write (merge);
    - Pull requests: Read and write;
    - Issues: Read and write;
    - Checks: Read;
    - Commit statuses: Read;
    - Metadata: Read.
- [ ] `mcpires segredo gravar GITHUB_TOKEN`
- [ ] No `~/.mcpires/config.toml`: `[github] repo_padrao = "dono/repo"`
- **Teste:** "liste os PRs abertos" (`github_prs`).

### 2.2 Cloudflare API
- [ ] Cloudflare → My Profile → API Tokens → **Create Token** → Custom token, com:
  - Zone: Zone Read, DNS Edit, Analytics Read, Cache Purge;
  - Account: Account Analytics Read, Workers Scripts Edit, Cloudflare Pages Read, Billing Read
    (para o `cloudflare_uso` ler o plano real da conta);
  - Zone: Workers Routes Edit;
  - Zone Resources: as zonas que o MCP pode mexer.
- [ ] `mcpires segredo gravar CLOUDFLARE_API_TOKEN`
- [ ] Copiar o **Account ID** (barra lateral do painel) para `[cloudflare] conta = "..."`.
- [ ] `sudo systemctl restart mcpires`
- **Teste:** "rode cloudflare_inventario" e "rode cloudflare_uso". A conta da Genesis está no
  **Workers Paid** (US$ 5/mês, já existente): o uso mostra o mês contra os 10 milhões incluídos
  e a projeção de excedente. Ligar o mcpires não muda esse custo.

### 2.3 Repositórios locais (áreas de trabalho)
- [ ] Clonar na VM os repositórios em que vai trabalhar e listar em `[areas.repos]`,
      ex.: `loja = "~/codigo/loja"`.
- **Teste:** "crie uma área de trabalho teste no repo loja" e depois "derrube a área teste".

---

## Bloco 3 — Marketing e lojas (quando for usar)

### 3.1 Google Search Console
É grátis e não precisa de faturamento. O projeto Google é só um "crachá" para a conta
de serviço.
- [ ] console.cloud.google.com → criar projeto (ex.: `mcpires`). **Não** ative faturamento.
- [ ] APIs & Services → Library → ativar **Google Search Console API** e **Site Verification API**.
- [ ] IAM & Admin → Service Accounts → Create → (sem papéis) → Keys → **Add key → JSON**.
- [ ] Na VM: `mcpires segredo gravar GOOGLE_SA_JSON < chave.json && shred -u chave.json`
- [ ] Search Console → cada propriedade → Settings → Users and permissions → adicionar o
      e-mail da conta de serviço como **Owner**. Domínio novo: o próprio `sc_verificar_dominio`
      já faz isso.
- **Teste:** "rode sc_sites", depois "sc_estado do sc-domain:seudominio.com".

### 3.2 Meta (Facebook e Instagram)
- [ ] O Instagram precisa ser conta **Business/Creator** ligada a uma **Página** do Facebook.
- [ ] developers.facebook.com → My Apps → **Create app** (tipo Business).
- [ ] business.facebook.com → Settings → Users → **System users** → criar (Admin) → Assign assets:
      a Página, a conta do Instagram e o catálogo.
- [ ] **Generate token** com:
  - pages_show_list, pages_read_engagement, pages_manage_posts, read_insights;
  - instagram_basic, instagram_content_publish, instagram_manage_insights;
  - catalog_management, business_management.

  Token de system user não expira.
- [ ] `mcpires segredo gravar META_TOKEN`
- [ ] No config, em `[meta]`:
  - `pagina`: id da Página;
  - `instagram`: id da conta do Instagram (Graph API Explorer: `me/accounts?fields=instagram_business_account`);
  - `catalogo`: id do catálogo (Commerce Manager).
- **Teste:** "rode meta_posts" e "meta_insights".

### 3.3 Lojas
**Nuvemshop:**
- [ ] Parceiros Nuvemshop → criar app → instalar na sua loja → guardar o **access token**
      e o **id da loja** (user_id).
- [ ] `mcpires segredo gravar NUVEMSHOP_TOKEN`
- [ ] Criar a seção `[lojas.<nome>]` no config (modelo comentado no `config.exemplo.toml`).

**Shopify:**
- [ ] Admin → Settings → Apps → **Develop apps** → criar → Admin API scopes
      `read_products, write_products, read_orders` → Install → copiar o token `shpat_...`.
- [ ] `mcpires segredo gravar SHOPIFY_TOKEN`

- **Teste:** "loja_info da <nome>" e "loja_produtos". Antes de qualquer mudança real, faça
  um `loja_aplicar` sem confirmar para ver o antes → depois.

### 3.4 Ticketmaster
- [ ] developer.ticketmaster.com → criar conta → My Apps → copiar a **Consumer Key**
      (grátis, 5.000 chamadas/dia).
- [ ] `mcpires segredo gravar TICKETMASTER_KEY`
- **Teste:** "busque shows em São Paulo em dezembro".

### 3.5 Painéis web logados (navegador)
- [ ] Para cada painel: gravar usuário e senha no cofre (ex.: `BLING_USUARIO`, `BLING_SENHA`)
      e pedir ao Claude um `navegador_login` com os seletores do formulário.
- **Teste:** `navegador_abrir` com `sessao=<nome>` mostra a tela de quem está logado.

---

## Bloco 4 — Opcionais

### 4.1 Telefonia (Twilio) — custa dinheiro para COMPRAR número
- [ ] Criar conta em twilio.com (o trial é grátis) → copiar **Account SID** e **Auth Token**.
- [ ] `mcpires segredo gravar TWILIO_ACCOUNT_SID` e `mcpires segredo gravar TWILIO_AUTH_TOKEN`
- [ ] Buscar, ver exigências e configurar funcionam sem gastar. Comprar só depois de você
      decidir pagar: `[telefonia] permitir_gasto = true` e `teto_mensal_usd = <valor>`.
- [ ] No Brasil, número exige pacote regulatório (CNPJ, endereço): veja `tel_regulatorio`.

### 4.2 Ollama na sua GPU
- [ ] Instalar o Ollama na máquina com GPU e baixar um modelo (`ollama pull qwen2.5:7b`).
- [ ] Ligar a VM à máquina da GPU por **Tailscale** (grátis, rede privada), nas duas máquinas.
- [ ] Na GPU: `OLLAMA_HOST=0.0.0.0` só na rede do Tailscale. O Ollama **não tem senha**:
      nunca abra a porta 11434 na internet.
- [ ] `[ollama] url = "http://<nome-tailscale-da-gpu>:11434"`
- **Teste:** "rode ollama_modelos", depois "dispare uma tarefa no qwen2.5:7b".

---

## Quando algo der errado
- `mcpires desligar` derruba tudo na hora (503); `mcpires ligar` volta.
- `journalctl -u mcpires -f`: log do servidor (sem tokens).
- `tail -f ~/.mcpires/auditoria.jsonl`: tudo que cada token fez.
- Vazou um token do MCP: `mcpires token revogar <nome>` e crie outro.
- Vazou um segredo do cofre: troque na origem (GitHub, Cloudflare...) e rode
  `mcpires segredo trocar NOME`.
