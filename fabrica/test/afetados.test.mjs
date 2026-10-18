import { test } from "node:test";
import assert from "node:assert/strict";
import { afetadosPor } from "../lib/comandos/afetados.mjs";

const todos = ["academia-x", "clinica-y", "studio-z"];

test("mudar_o_molde_afeta_todos_os_clientes", () => {
  assert.deepEqual(afetadosPor(["fabrica/moldes/servico-local/index.liquid"], todos), todos);
  assert.deepEqual(afetadosPor(["lib/build.mjs"], todos), todos);
});

test("mudar_um_cliente_afeta_so_ele", () => {
  assert.deepEqual(afetadosPor(["fabrica/clientes/clinica-y.json", "fabrica/README.md"], todos), ["clinica-y"]);
});

test("mudar_so_documentacao_nao_afeta_ninguem", () => {
  assert.deepEqual(afetadosPor(["fabrica/SPEC.md", "fabrica/DECISOES.md"], todos), []);
});
