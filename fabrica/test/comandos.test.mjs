import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { rodar } from "./cli.test.mjs";
import { raizTemporaria, gravarCliente, copia } from "./ajuda.mjs";

test("novo_cria_rascunho_com_tudo_a_confirmar_e_build_funciona", () => {
  const raiz = raizTemporaria();
  const env = { FABRICA_RAIZ: raiz, FABRICA_SEM_METRICAS: "1" };
  assert.equal(rodar(["novo", "demo"], env).status, 0);
  assert.equal(rodar(["validar", "demo"], env).status, 0);
  assert.equal(rodar(["build", "demo"], env).status, 0);
  assert.ok(existsSync(join(raiz, "dist", "demo", "index.html")));
  assert.equal(rodar(["novo", "demo"], env).status, 2);
});

test("validar_sai_um_com_a_lista_de_erros", () => {
  const raiz = raizTemporaria();
  writeFileSync(join(raiz, "clientes", "ruim.json"), JSON.stringify({ versao: 1, slug: "ruim" }));
  const r = rodar(["validar", "ruim"], { FABRICA_RAIZ: raiz });
  assert.equal(r.status, 1);
  assert.match(r.stderr, /marca: campo obrigatório ausente/);
});

test("remover_recusa_cliente_ativo_no_ar", () => {
  const raiz = raizTemporaria();
  const env = { FABRICA_RAIZ: raiz, FABRICA_SEM_METRICAS: "1" };
  const c = copia(); c.slug = "pub"; c.status = "ativo"; c.confirmar = [];
  gravarCliente(raiz, c);
  assert.equal(rodar(["remover", "pub"], env).status, 2);
  assert.ok(existsSync(join(raiz, "clientes", "pub.json")));
});

test("remover_apaga_cliente_nao_publicado", () => {
  const raiz = raizTemporaria();
  const env = { FABRICA_RAIZ: raiz, FABRICA_SEM_METRICAS: "1" };
  rodar(["novo", "tchau"], env);
  assert.equal(rodar(["remover", "tchau"], env).status, 0);
  assert.equal(existsSync(join(raiz, "clientes", "tchau.json")), false);
});

test("slug_com_caminho_e_recusado", () => {
  const raiz = raizTemporaria();
  assert.equal(rodar(["build", "../../etc"], { FABRICA_RAIZ: raiz }).status, 2);
});

test("ajuste_de_cliente_que_nao_existe_e_recusado", () => {
  const raiz = raizTemporaria();
  const arq = join(raiz, "corpo.md");
  writeFileSync(arq, "### Cliente (slug)\n\nnao-existe\n\n### O que mudar\n\nTrocar o horário de sábado.\n");
  assert.equal(rodar(["ajuste", arq], { FABRICA_RAIZ: raiz }).status, 2);
});

test("ajuste_valido_devolve_o_slug", () => {
  const raiz = raizTemporaria();
  const c = copia(); c.slug = "loja-ok"; gravarCliente(raiz, c);
  const arq = join(raiz, "corpo.md");
  writeFileSync(arq, "### Cliente (slug)\n\nloja-ok\n\n### O que mudar\n\nTrocar o horário de sábado.\n");
  const r = rodar(["ajuste", arq, "--json"], { FABRICA_RAIZ: raiz });
  assert.equal(r.status, 0);
  assert.equal(JSON.parse(r.stdout).slug, "loja-ok");
});
