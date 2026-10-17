import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const BIN = fileURLToPath(new URL("../bin/fabrica.mjs", import.meta.url));
export const rodar = (args, env = {}) => spawnSync(process.execPath, [BIN, ...args], { encoding: "utf8", env: { ...process.env, ...env } });

test("ajuda_lista_os_comandos_e_sai_zero", () => {
  const r = rodar(["--help"]);
  assert.equal(r.status, 0);
  assert.match(r.stdout, /códigos de saída/);
});

test("comando_desconhecido_sai_dois", () => {
  const r = rodar(["xyz"]);
  assert.equal(r.status, 2);
  assert.match(r.stderr, /comando desconhecido/);
});
