import { test } from "node:test";
import assert from "node:assert/strict";
import { lerBriefing, slugificar } from "../lib/briefing.mjs";

const corpo = `### Nome do negócio

Clínica Fisio Ação

### Ramo

fisioterapia esportiva

### Cidade

Joinville

### UF

SC

### WhatsApp

(47) 99999-0000

### Serviços e preços

Fisioterapia R$ 150 a sessão; Pilates clínico

### Endereço

_No response_
`;

test("briefing_do_formulario_vira_campos_e_slug", () => {
  const b = lerBriefing(corpo);
  assert.equal(b.slug, "clinica-fisio-acao");
  assert.equal(b.campos.ramo, "fisioterapia esportiva");
  assert.deepEqual(b.faltando, []);
  assert.equal("endereco" in b.campos, false);
});

test("campo_obrigatorio_vazio_aparece_em_faltando", () => {
  const b = lerBriefing(corpo.replace("(47) 99999-0000", "_No response_"));
  assert.deepEqual(b.faltando, ["whatsapp"]);
});

test("slug_tira_acento_e_simbolo_e_corta_em_40", () => {
  assert.equal(slugificar("  Açaí & Cia — Centro!! "), "acai-cia-centro");
  assert.ok(slugificar("x".repeat(80)).length <= 40);
});

import { lerAjuste } from "../lib/briefing.mjs";

test("ajuste_do_formulario_vira_slug_e_pedido", () => {
  const a = lerAjuste("### Cliente (slug)\n\nClinica-Fisio-Acao\n\n### O que mudar\n\nSábado passa a abrir das 8h às 12h.\n");
  assert.deepEqual(a, { slug: "clinica-fisio-acao", pedido: "Sábado passa a abrir das 8h às 12h." });
});
