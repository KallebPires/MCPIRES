// Integração com Chromium de verdade (sem Lighthouse, --rapido). Pulado se não
// houver navegador na máquina: o CI instala, a máquina de alguém pode não ter.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { join } from "node:path";
import { raizTemporaria, gravarCliente, copia } from "./ajuda.mjs";
import { build } from "../lib/build.mjs";
import { avaliar } from "../lib/avaliador/avaliar.mjs";
import { chromium } from "playwright";
import { CHROMIUM } from "../lib/avaliador/rede.mjs";

// Chromium fixo (FABRICA_CHROMIUM / máquina de dev) ou o que o Playwright instalou (CI).
const semNavegador = !CHROMIUM && !existsSync(chromium.executablePath());

test("site_do_exemplo_passa_nas_regras_duras", { skip: semNavegador, timeout: 120000 }, async () => {
  const raiz = raizTemporaria();
  const c = copia(); c.slug = "aval-ok"; gravarCliente(raiz, c);
  const { hash } = await build("aval-ok");
  const r = await avaliar({ slug: "aval-ok", rapido: true });
  assert.deepEqual(r.reprovacoes, []);
  assert.equal(r.hash, hash);
  assert.ok(existsSync(join(raiz, "relatorios", "aval-ok", `${hash}.json`)));
});

test("site_adulterado_reprova_com_o_motivo", { skip: semNavegador, timeout: 120000 }, async () => {
  const raiz = raizTemporaria();
  const c = copia(); c.slug = "aval-ruim"; gravarCliente(raiz, c);
  await build("aval-ruim");
  const arq = join(raiz, "dist", "aval-ruim", "index.html");
  // Simula molde quebrado: número errado no WhatsApp e uma foto que não existe.
  const html = readFileSync(arq, "utf8")
    .replaceAll("wa.me/5547999990000", "wa.me/5511900000000")
    .replace(/<img src="[^"]+"/, '<img src="nao-existe.jpg"');
  writeFileSync(arq, html);
  const r = await avaliar({ slug: "aval-ruim", rapido: true });
  const regras = r.reprovacoes.map((x) => x.regra);
  assert.equal(r.aprovado, false);
  assert.ok(regras.includes("whatsapp_correto"), regras.join(","));
  assert.ok(regras.includes("imagens_quebradas"), regras.join(","));
});
