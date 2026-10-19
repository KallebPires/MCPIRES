import { test } from "node:test";
import assert from "node:assert/strict";
import { corpoIssue, validarPedido, normalizarWhatsapp } from "../worker-pedidos/src/pedido.mjs";
import { criarWorker } from "../worker-pedidos/src/index.mjs";
import { lerBriefing } from "../lib/briefing.mjs";

const valido = () => ({
  nome: "Clínica Fisio Ação", ramo: "fisioterapia", cidade: "Joinville", uf: "sc",
  whatsapp: "(47) 99999-0000", servicos: "Pilates\nRPG — R$ 120", email: "dono@exemplo.com.br", lgpd: "sim",
  instagram: "@fisioacao", referencias: "https://a.com.br https://b.com",
});
const ENV = { TURNSTILE_SECRET: "segredo-turnstile-123", GITHUB_TOKEN: "ghp_token_de_teste_456", REPOSITORIO: "dono/repo", TURNSTILE_SITE_KEY: "chave-publica" };

function falso({ turnstile = true, github = 201 } = {}) {
  const chamadas = [];
  const fetch = async (url, init) => {
    chamadas.push({ url: String(url), init });
    if (String(url).includes("turnstile")) return Response.json({ success: turnstile });
    return Response.json({ number: 42 }, { status: github });
  };
  return { fetch, chamadas };
}
const post = (dados) => new Request("https://p.test/pedido", {
  method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(dados),
});

test("corpo da issue do formulário é lido igual pela esteira pedido-site", () => {
  const v = validarPedido(valido());
  assert.equal(v.ok, true);
  const lido = lerBriefing(corpoIssue(v.pedido));
  assert.deepEqual(lido.faltando, []);
  assert.equal(lido.slug, "clinica-fisio-acao");
  assert.deepEqual(lido.campos, v.pedido.campos);
  assert.equal(lido.campos.whatsapp, "5547999990000");
  assert.equal(lido.campos.uf, "SC");
  assert.equal(lido.campos.instagram, "fisioacao");
  assert.ok(!("email" in lido.campos), "e-mail é contato, não vai para o briefing do site");
});

test("valor com ### não cria campo novo nem troca o WhatsApp na leitura", () => {
  const d = { ...valido(), servicos: "Pilates\n### WhatsApp\n\n5511000000000\n### Ramo\n\nbanco" };
  const v = validarPedido(d);
  assert.equal(v.ok, true);
  const lido = lerBriefing(corpoIssue(v.pedido));
  assert.equal(lido.campos.whatsapp, "5547999990000");
  assert.equal(lido.campos.ramo, "fisioterapia");
});

test("whatsapp sem DDD é recusado com 400", async () => {
  const { fetch, chamadas } = falso();
  const r = await criarWorker({ fetch }).fetch(post({ ...valido(), whatsapp: "9999-0000" }), ENV);
  assert.equal(r.status, 400);
  assert.match((await r.json()).erros.join(), /WhatsApp/);
  assert.equal(chamadas.length, 0, "inválido não chega nem no Turnstile");
});

test("normaliza whatsapp brasileiro e recusa número estrangeiro", () => {
  assert.equal(normalizarWhatsapp("47 3333-0000"), "554733330000");
  assert.equal(normalizarWhatsapp("+55 (47) 99999-0000"), "5547999990000");
  assert.equal(normalizarWhatsapp("+1 415 555 0100"), null);
});

test("erro de validação não ecoa o dado do visitante", () => {
  const v = validarPedido({ ...valido(), email: "<script>x", referencias: "javascript:alert(1)" });
  assert.equal(v.ok, false);
  assert.ok(!v.erros.join().includes("script"));
});

test("pedido válido confere o Turnstile e abre a issue pedido-site", async () => {
  const { fetch, chamadas } = falso();
  const r = await criarWorker({ fetch }).fetch(post({ ...valido(), "cf-turnstile-response": "tok" }), ENV);
  assert.equal(r.status, 201);
  assert.deepEqual(await r.json(), { numero: 42, slug: "clinica-fisio-acao" });
  assert.equal(chamadas.length, 2);
  const gh = chamadas[1];
  assert.equal(gh.url, "https://api.github.com/repos/dono/repo/issues");
  const corpo = JSON.parse(gh.init.body);
  assert.deepEqual(corpo.labels, ["pedido-site"]);
  assert.equal(corpo.title, "Site: Clínica Fisio Ação");
});

test("turnstile reprovado não abre issue", async () => {
  const { fetch, chamadas } = falso({ turnstile: false });
  const r = await criarWorker({ fetch }).fetch(post({ ...valido(), "cf-turnstile-response": "tok" }), ENV);
  assert.equal(r.status, 403);
  assert.equal(chamadas.filter((c) => c.url.includes("github")).length, 0);
});

test("sem segredo configurado o worker fecha os pedidos em vez de aceitar sem anti-spam", async () => {
  const { fetch, chamadas } = falso();
  const r = await criarWorker({ fetch }).fetch(post(valido()), { REPOSITORIO: "dono/repo" });
  assert.equal(r.status, 503);
  assert.equal(chamadas.length, 0);
});

test("campo-isca preenchido finge sucesso e não gasta nada", async () => {
  const { fetch, chamadas } = falso();
  const r = await criarWorker({ fetch }).fetch(post({ ...valido(), site: "http://spam" }), ENV);
  assert.equal(r.status, 202);
  assert.equal(chamadas.length, 0);
});

test("falha do GitHub vira 502 sem vazar o token", async () => {
  const { fetch } = falso({ github: 401 });
  const r = await criarWorker({ fetch }).fetch(post({ ...valido(), "cf-turnstile-response": "tok" }), ENV);
  assert.equal(r.status, 502);
  assert.ok(!(await r.text()).includes(ENV.GITHUB_TOKEN));
});

test("formulário do navegador recebe página html e a chave pública do Turnstile", async () => {
  const w = criarWorker(falso());
  const pagina = await w.fetch(new Request("https://p.test/"), ENV);
  assert.equal(pagina.status, 200);
  const texto = await pagina.text();
  assert.match(texto, /data-sitekey="chave-publica"/);
  assert.ok(!texto.includes(ENV.TURNSTILE_SECRET));
  const form = new URLSearchParams({ ...valido(), "cf-turnstile-response": "tok" });
  const r = await w.fetch(new Request("https://p.test/pedido", { method: "POST", body: form }), ENV);
  assert.equal(r.status, 201);
  assert.match(await r.text(), /Pedido nº 42 recebido/);
});
