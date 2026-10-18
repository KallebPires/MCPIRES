import { test } from "node:test";
import assert from "node:assert/strict";
import { raizTemporaria, gravarCliente, copia } from "./ajuda.mjs";
import { gerarRelatorio, disponibilidade, nomeMes } from "../lib/relatorio.mjs";
import { executar as listar } from "../lib/comandos/listar.mjs";
import { writeFileSync } from "node:fs";
import { join } from "node:path";

const FIM_OUT = Date.UTC(2026, 10, 1); // outubro inteiro já passou

test("mes_sem_quedas_fica_100", () => {
  assert.equal(disponibilidade("2026-10", [], FIM_OUT), "100,0%");
});

test("queda_de_um_dia_em_outubro_desconta_um_trinta_e_um_avos", () => {
  // 1 dia fora em 31: 96,77...% arredondado para baixo
  const r = disponibilidade("2026-10", [{ abertura: "2026-10-10T00:00:00Z", fechamento: "2026-10-11T00:00:00Z" }], FIM_OUT);
  assert.equal(r, "96,7%");
});

test("queda_que_comecou_no_mes_anterior_conta_so_a_parte_do_mes", () => {
  const r = disponibilidade("2026-10", [{ abertura: "2026-09-30T00:00:00Z", fechamento: "2026-10-01T12:00:00Z" }], FIM_OUT);
  assert.equal(r, "98,3%");
});

test("queda_ainda_aberta_conta_ate_agora", () => {
  const agora = Date.UTC(2026, 9, 11); // 10 dias de outubro passados
  const r = disponibilidade("2026-10", [{ abertura: "2026-10-10T00:00:00Z", fechamento: null }], agora);
  assert.equal(r, "90,0%");
});

test("mes_futuro_ou_sem_monitor_diz_sem_dados_e_nao_100", () => {
  assert.equal(disponibilidade("2026-12", [], FIM_OUT), "sem dados");
  assert.equal(disponibilidade("2026-10", [], FIM_OUT, "2026-11-05T00:00:00Z"), "sem dados");
});

test("mes_invalido_e_recusado", () => {
  assert.throws(() => nomeMes("2026-13"), (e) => e.codigo === 2);
  assert.equal(nomeMes("2026-10"), "outubro de 2026");
});

test("relatorio_mostra_ajustes_e_escapa_texto", async () => {
  const raiz = raizTemporaria();
  const c = copia(); c.slug = "rel-teste"; gravarCliente(raiz, c);
  const r = await gerarRelatorio({ slug: "rel-teste", mes: "2026-10", nota: 93, agora: FIM_OUT,
    ajustes: [{ data: "2026-10-05", titulo: "Horário <b>novo</b> de sábado" }], incidentes: [] });
  assert.match(r.html, /100,0%/);
  assert.match(r.html, /Horário &lt;b&gt;novo&lt;\/b&gt; de sábado/);
  assert.match(r.html, /Nenhum incidente/);
  assert.match(r.html, /<td>05\/10<\/td>/);
});

test("listar_por_status_nao_quebra_com_json_invalido", async () => {
  const raiz = raizTemporaria();
  const a = copia(); a.slug = "ativo-um"; a.status = "ativo"; gravarCliente(raiz, a);
  const b = copia(); b.slug = "rasc-um"; gravarCliente(raiz, b);
  writeFileSync(join(raiz, "clientes", "quebrado.json"), "{");
  const r = await listar(["--status", "ativo"]);
  assert.deepEqual(r.clientes.map((c) => c.slug), ["ativo-um"]);
});
