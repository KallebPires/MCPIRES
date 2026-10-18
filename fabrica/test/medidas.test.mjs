import { test } from "node:test";
import assert from "node:assert/strict";
import { montarMedidas } from "../lib/medidas.mjs";

const prs = [
  { headRefName: "ajuste/clinica-x-12", mergedAt: "2026-10-05T10:00:00Z", title: "Ajuste: clinica-x" },
  { headRefName: "ajuste/clinica-x-15", mergedAt: null, title: "Ajuste: clinica-x" },
  { headRefName: "ajuste/clinica-x-9", mergedAt: "2026-09-28T10:00:00Z", title: "Ajuste: clinica-x" },
  { headRefName: "ajuste/clinica-xy-3", mergedAt: "2026-10-06T10:00:00Z", title: "Ajuste: clinica-xy" },
  { headRefName: "site/clinica-x", mergedAt: "2026-10-01T10:00:00Z", title: "Site: clinica-x" },
];

test("so_ajustes_mergeados_no_mes_e_do_proprio_cliente_contam", () => {
  const m = montarMedidas({ slug: "clinica-x", mes: "2026-10", prs, issues: [] });
  assert.deepEqual(m.ajustes.map((a) => a.data), ["2026-10-05"]);
});

test("queda_de_outro_cliente_com_prefixo_parecido_nao_conta", () => {
  const issues = [
    { title: "Fora do ar: clinica-xy", createdAt: "2026-10-02T00:00:00Z", closedAt: "2026-10-02T03:00:00Z" },
    { title: "Fora do ar: clinica-x", createdAt: "2026-09-30T21:00:00Z", closedAt: "2026-10-01T03:00:00Z" },
    { title: "Fora do ar: clinica-x", createdAt: "2026-08-01T00:00:00Z", closedAt: "2026-08-01T03:00:00Z" },
  ];
  const m = montarMedidas({ slug: "clinica-x", mes: "2026-10", prs: [], issues });
  assert.equal(m.incidentes.length, 1);
  assert.equal(m.incidentes[0].abertura, "2026-09-30T21:00:00Z");
});

import { limparTitulo } from "../lib/medidas.mjs";

test("titulo_do_ajuste_perde_so_o_prefixo_e_nao_corta_acento", () => {
  assert.equal(limparTitulo("Ajuste: sábado das 8h às 12h", "clinica-x"), "sábado das 8h às 12h");
  assert.equal(limparTitulo("Ajuste: clinica-x — novo preço do pilates", "clinica-x"), "novo preço do pilates");
  assert.equal(limparTitulo("Ajuste: clinica-x", "clinica-x"), "Ajuste no site");
});

test("ajuste de outro cliente com prefixo igual não entra no relatório", () => {
  const prs = [
    { headRefName: "ajuste/padaria-7", mergedAt: "2026-09-10T12:00:00Z", title: "Ajuste: padaria — horário" },
    { headRefName: "ajuste/padaria-centro-8", mergedAt: "2026-09-11T12:00:00Z", title: "Ajuste: padaria-centro — foto" },
    { headRefName: "ajuste/padaria-x", mergedAt: "2026-09-12T12:00:00Z", title: "Ajuste: padaria — sem número" },
  ];
  const { ajustes } = montarMedidas({ slug: "padaria", mes: "2026-09", prs, issues: [] });
  assert.deepEqual(ajustes.map((a) => a.titulo), ["horário"]);
});
