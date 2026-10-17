import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, writeFileSync, readFileSync, existsSync } from "node:fs";
import { join } from "node:path";
import { raizTemporaria, gravarCliente, copia } from "./ajuda.mjs";
import { build } from "../lib/build.mjs";
import { publicar, despublicar } from "../lib/publicar/publicar.mjs";
import { ErroFabrica } from "../lib/erros.mjs";

beforeEach(() => {
  process.env.CLOUDFLARE_API_TOKEN = "teste";
  process.env.CLOUDFLARE_ACCOUNT_ID = "conta";
  delete process.env.FABRICA_DOMINIO;
});

async function preparar({ ativo = true, aprovado = true, confirmar = [] } = {}) {
  const raiz = raizTemporaria();
  const c = copia(); c.slug = "loja-teste"; c.status = ativo ? "ativo" : "rascunho"; c.confirmar = confirmar;
  gravarCliente(raiz, c);
  const { hash } = await build("loja-teste");
  mkdirSync(join(raiz, "relatorios", "loja-teste"), { recursive: true });
  writeFileSync(join(raiz, "relatorios", "loja-teste", `${hash}.json`), JSON.stringify({ aprovado }));
  return { raiz, hash };
}

// wrangler falso: guarda os argumentos e devolve a saída pedida.
const wranglerFalso = (saida = "Deployed fab-loja-teste", codigo = 0) => {
  const chamadas = [];
  const fn = async (args) => { chamadas.push(args); return { codigo, saida }; };
  fn.chamadas = chamadas;
  return fn;
};
const site = (hash, status = 200) => async () => ({ status, text: async () => `<meta name="fabrica-build" content="${hash}">` });

test("publicar_sem_relatorio_aprovado_e_recusado", async () => {
  await preparar({ aprovado: false });
  const w = wranglerFalso();
  await assert.rejects(publicar({ slug: "loja-teste", wrangler: w }), (e) => e.codigo === 1 && /avaliação aprovada/.test(e.message));
  assert.equal(w.chamadas.length, 0);
});

test("publicar_cliente_em_rascunho_em_producao_e_recusado", async () => {
  await preparar({ ativo: false });
  await assert.rejects(publicar({ slug: "loja-teste", wrangler: wranglerFalso() }), (e) => e.codigo === 1 && /status "rascunho"/.test(e.message));
});

test("publicar_com_confirmar_pendente_e_recusado", async () => {
  const raiz = raizTemporaria();
  const c = copia(); c.slug = "loja-teste"; c.status = "rascunho"; c.confirmar = ["contato.whatsapp"];
  gravarCliente(raiz, c);
  await build("loja-teste");
  // O schema já impede ativo com confirmar; aqui o rascunho é barrado antes de chegar nisso.
  await assert.rejects(publicar({ slug: "loja-teste", wrangler: wranglerFalso() }), (e) => e.codigo === 1);
});

test("sem_credenciais_da_cloudflare_sai_com_erro_de_ambiente", async () => {
  await preparar();
  delete process.env.CLOUDFLARE_API_TOKEN;
  await assert.rejects(publicar({ slug: "loja-teste", wrangler: wranglerFalso() }), (e) => e instanceof ErroFabrica && e.codigo === 3);
});

test("publicar_confere_a_url_e_aceita_o_hash_certo", async () => {
  const { hash } = await preparar();
  const w = wranglerFalso();
  const r = await publicar({ slug: "loja-teste", wrangler: w, fetchFn: site(hash), intervaloMs: 0 });
  assert.equal(r.url, "https://loja-teste.genesisinnovation.io/");
  assert.equal(r.hash, hash);
  assert.deepEqual(w.chamadas[0].slice(0, 2), ["deploy", "--config"]);
});

test("conferencia_com_hash_errado_falha_mesmo_com_deploy_ok", async () => {
  await preparar();
  await assert.rejects(publicar({ slug: "loja-teste", wrangler: wranglerFalso(), fetchFn: site("velho"), intervaloMs: 0 }),
    (e) => e.codigo === 4 && /não está servindo o build/.test(e.message));
});

test("wrangler_com_erro_vira_erro_externo_com_a_cauda_da_saida", async () => {
  await preparar();
  await assert.rejects(publicar({ slug: "loja-teste", wrangler: wranglerFalso("Authentication error [code: 10000]", 1) }),
    (e) => e.codigo === 4 && e.detalhes.some((d) => d.includes("10000")));
});

test("preview_vai_para_workers_dev_com_noindex", async () => {
  const { raiz, hash } = await preparar({ ativo: false });
  const w = wranglerFalso("Deployed\n  https://fabp-loja-teste.kallebpires.workers.dev\n");
  const r = await publicar({ slug: "loja-teste", preview: true, wrangler: w, fetchFn: site(hash), intervaloMs: 0 });
  assert.equal(r.url, "https://fabp-loja-teste.kallebpires.workers.dev");
  assert.match(readFileSync(join(raiz, "dist", "loja-teste", "_headers"), "utf8"), /X-Robots-Tag: noindex/);
  const config = JSON.parse(readFileSync(w.chamadas[0][2], "utf8"));
  assert.equal(config.name, "fabp-loja-teste");
  assert.equal(config.routes, undefined);
});

test("sem_dominio_proprio_publica_em_workers_dev", async () => {
  process.env.FABRICA_DOMINIO = "kallebpires.workers.dev";
  const { hash } = await preparar();
  const w = wranglerFalso("https://fab-loja-teste.kallebpires.workers.dev");
  const r = await publicar({ slug: "loja-teste", wrangler: w, fetchFn: site(hash), intervaloMs: 0 });
  assert.equal(r.url, "https://fab-loja-teste.kallebpires.workers.dev");
});

test("despublicar_apaga_o_worker_e_confere_fora_do_ar", async () => {
  await preparar();
  const w = wranglerFalso("Successfully deleted fab-loja-teste");
  const r = await despublicar({ slug: "loja-teste", wrangler: w, fetchFn: site("x", 404), intervaloMs: 0 });
  assert.deepEqual(w.chamadas[0], ["delete", "fab-loja-teste"]);
  assert.equal(r.conferido, true);
});

test("despublicar_que_nao_tira_do_ar_falha", async () => {
  const { hash } = await preparar();
  await assert.rejects(despublicar({ slug: "loja-teste", wrangler: wranglerFalso(), fetchFn: site(hash), intervaloMs: 0 }),
    (e) => e.codigo === 4 && /ainda serve/.test(e.message));
});
