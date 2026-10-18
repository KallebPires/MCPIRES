import { test } from "node:test";
import assert from "node:assert/strict";
import { aplicarRegras } from "../lib/avaliador/regras.mjs";

// Medidas de um site bom; cada teste estraga uma coisa só.
const base = () => ({
  mobile: { largura: 390, scrollWidth: 390, h1: 1, imgs: 3, imgsOk: 3, imgsSemAlt: 0, meta: { title: true, descricao: true, lang: true, viewport: true }, toquesPequenos: 0, textoPequeno: 0, errosJs: 0 },
  desktop: { largura: 1280, scrollWidth: 1280, linhasLongas: 0, errosJs: 0 },
  axe: { critical: 0, serious: 0, moderate: 0, minor: 0 },
  extras: { alturaTela: 844, waNumeros: ["5547999990000"], waTotal: 6, waMenorTopo: 500, hashPagina: "abc" },
  design: { nota: 93 },
  esperado: { whatsapp: "5547999990000", hash: "abc" },
  lighthouse: { cls: 0.01, lcp_ms: 1800, performance: 0.95 },
});
const regras = (m) => aplicarRegras(m).reprovacoes.map((r) => r.regra);

test("site_bom_passa_nas_regras_duras", () => {
  const r = aplicarRegras(base());
  assert.equal(r.aprovado, true);
  assert.deepEqual(r.avisos, []);
});

test("site_sem_whatsapp_na_primeira_tela_reprova", () => {
  const m = base(); m.extras.waMenorTopo = 912;
  assert.deepEqual(regras(m), ["acao_na_primeira_tela"]);
  m.extras.waMenorTopo = null;
  assert.deepEqual(regras(m), ["acao_na_primeira_tela"]);
});

test("whatsapp_de_outro_numero_reprova", () => {
  const m = base(); m.extras.waNumeros = ["5547999990000", "5511900000000"];
  assert.deepEqual(regras(m), ["whatsapp_correto"]);
});

test("imagem_quebrada_reprova", () => {
  const m = base(); m.mobile.imgsOk = 2;
  assert.deepEqual(regras(m), ["imagens_quebradas"]);
});

test("hash_divergente_reprova", () => {
  const m = base(); m.extras.hashPagina = "velho";
  assert.deepEqual(regras(m), ["hash_do_build"]);
});

test("rolagem_horizontal_no_celular_reprova", () => {
  const m = base(); m.mobile.scrollWidth = 420;
  assert.deepEqual(regras(m), ["rolagem_horizontal_celular"]);
});

test("acessibilidade_grave_reprova_e_moderada_nao", () => {
  const m = base(); m.axe.moderate = 3;
  assert.deepEqual(regras(m), []);
  m.axe.serious = 1;
  assert.deepEqual(regras(m), ["acessibilidade_grave"]);
});

test("cls_alto_reprova", () => {
  const m = base(); m.lighthouse.cls = 0.25;
  assert.deepEqual(regras(m), ["estabilidade_visual_cls"]);
});

test("lcp_alto_so_avisa", () => {
  const m = base(); m.lighthouse.lcp_ms = 5700; m.lighthouse.performance = 0.7;
  const r = aplicarRegras(m);
  assert.equal(r.aprovado, true);
  assert.deepEqual(r.avisos.map((a) => a.regra).sort(), ["lcp", "performance"]);
});

test("sem_lighthouse_nao_inventa_regra_de_cls", () => {
  const m = base(); m.lighthouse = null;
  assert.equal(aplicarRegras(m).aprovado, true);
});
