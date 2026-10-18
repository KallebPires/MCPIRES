import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { raizTemporaria, gravarCliente, copia } from "./ajuda.mjs";
import { executar } from "../lib/comandos/fotos.mjs";
import { ErroFabrica } from "../lib/erros.mjs";

const fakePexels = (fotoUrl) => async () => ({ ok: true, json: async () => ({ photos: fotoUrl ? [{ src: { large: fotoUrl }, alt: "uma foto", photographer: "Fulano" }] : [] }) });

test("sem_chave_de_foto_sai_com_erro_de_ambiente", async () => {
  const raiz = raizTemporaria(); delete process.env.PEXELS_API_KEY; delete process.env.UNSPLASH_ACCESS_KEY;
  const c = copia(); c.slug = "foto-um"; c.sobre.foto = { busca: "gym" }; gravarCliente(raiz, c);
  await assert.rejects(executar(["foto-um"]), (e) => e instanceof ErroFabrica && e.codigo === 3);
});

test("busca_vira_foto_real_no_json", async () => {
  const raiz = raizTemporaria(); process.env.PEXELS_API_KEY = "teste";
  const c = copia(); c.slug = "foto-dois"; c.sobre.foto = { busca: "gym" }; gravarCliente(raiz, c);
  const r = await executar(["foto-dois"], { fetchFn: fakePexels("https://images.pexels.com/photos/1/x.jpeg") });
  assert.deepEqual(r.trocadas, ["sobre.foto"]);
  const salvo = JSON.parse(readFileSync(join(raiz, "clientes", "foto-dois.json"), "utf8"));
  assert.deepEqual(salvo.sobre.foto, { url: "https://images.pexels.com/photos/1/x.jpeg", alt: "uma foto", credito: "Fulano / Pexels" });
  delete process.env.PEXELS_API_KEY;
});

test("busca_sem_resultado_falha_alto_em_vez_de_pagina_sem_foto", async () => {
  const raiz = raizTemporaria(); process.env.PEXELS_API_KEY = "teste";
  const c = copia(); c.slug = "foto-tres"; c.hero.foto = { busca: "zzzz" }; gravarCliente(raiz, c);
  await assert.rejects(executar(["foto-tres"], { fetchFn: fakePexels(null) }), (e) => e.codigo === 1 && /zzzz/.test(e.detalhes[0]));
  delete process.env.PEXELS_API_KEY;
});
