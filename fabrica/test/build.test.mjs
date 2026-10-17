import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { raizTemporaria, gravarCliente, copia } from "./ajuda.mjs";
import { build, brl } from "../lib/build.mjs";
import { ErroFabrica } from "../lib/erros.mjs";

function cliente(mudar = (c) => c, slug = "studio-teste") {
  const raiz = raizTemporaria();
  const c = copia(); c.slug = slug; mudar(c);
  gravarCliente(raiz, c);
  return { raiz, slug, html: () => readFileSync(join(raiz, "dist", slug, "index.html"), "utf8") };
}

test("build_repetido_gera_bytes_identicos", async () => {
  const t = cliente();
  const a = await build(t.slug); const h1 = t.html();
  const b = await build(t.slug); const h2 = t.html();
  assert.equal(a.hash, b.hash);
  assert.equal(h1, h2);
});

test("mudar_campo_do_cliente_muda_o_hash", async () => {
  const t = cliente();
  const a = await build(t.slug);
  const c = JSON.parse(readFileSync(join(t.raiz, "clientes", `${t.slug}.json`), "utf8"));
  c.faq = [];
  gravarCliente(t.raiz, c);
  const b = await build(t.slug);
  assert.notEqual(a.hash, b.hash);
});

test("hash_do_build_vai_no_html", async () => {
  const t = cliente();
  const { hash } = await build(t.slug);
  assert.match(t.html(), new RegExp(`<meta name="fabrica-build" content="${hash}">`));
});

test("json_invalido_nao_escreve_nada", async () => {
  const t = cliente((c) => { c.contato.whatsapp = "errado"; });
  await assert.rejects(build(t.slug), (e) => e instanceof ErroFabrica && e.codigo === 1);
  assert.equal(existsSync(join(t.raiz, "dist", t.slug)), false);
});

test("arquivo_que_nao_e_json_falha_sem_citar_o_conteudo", async () => {
  const raiz = raizTemporaria();
  writeFileSync(join(raiz, "clientes", "quebrado.json"), '{"segredo": 5547999 ');
  await assert.rejects(build("quebrado"), (e) => e.codigo === 1 && !/5547999/.test(e.message));
});

test("foto_sem_url_bloqueia_o_build", async () => {
  const t = cliente((c) => { c.sobre.foto = { busca: "gym" }; });
  await assert.rejects(build(t.slug), (e) => e.codigo === 1 && e.detalhes.includes("sobre.foto"));
});

test("html_tem_exatamente_um_h1", async () => {
  const t = cliente();
  await build(t.slug);
  assert.equal(t.html().match(/<h1[\s>]/g).length, 1);
});

test("todo_botao_de_acao_aponta_para_o_whatsapp_do_cliente", async () => {
  const t = cliente((c) => { c.contato.whatsapp = "5511912345678"; });
  await build(t.slug);
  const links = [...t.html().matchAll(/href="(https:\/\/wa\.me\/[^"?]+)/g)].map((m) => m[1]);
  assert.ok(links.length >= 4);
  assert.ok(links.every((l) => l === "https://wa.me/5511912345678"));
  assert.doesNotMatch(t.html(), /href="#"/);
});

test("secao_de_depoimentos_some_quando_vazia", async () => {
  const t = cliente((c) => { c.depoimentos = []; });
  await build(t.slug);
  assert.doesNotMatch(t.html(), /id="depoimentos"/);
  const u = cliente((c) => { c.depoimentos = [{ texto: "Melhor lugar para treinar na cidade, recomendo.", nome: "Ana" }]; });
  await build(u.slug);
  assert.match(u.html(), /id="depoimentos"/);
});

test("preco_em_centavos_sai_formatado_em_reais", async () => {
  assert.equal(brl(18900), "R$ 189,00");
  assert.equal(brl(123456789), "R$ 1.234.567,89");
  assert.equal(brl(5), "R$ 0,05");
  const t = cliente();
  await build(t.slug);
  assert.match(t.html(), /R\$ 189,00 <small>\/mês<\/small>/);
  assert.match(t.html(), /Sob consulta/);
});

test("texto_do_cliente_e_escapado_no_html", async () => {
  const t = cliente((c) => { c.hero.titulo = "Treino <script>x</script>"; });
  await build(t.slug);
  assert.doesNotMatch(t.html(), /<script>x<\/script>/);
});

test("json_ld_nao_pode_ser_fechado_por_texto_do_cliente", async () => {
  const t = cliente((c) => { c.marca.descricao = "Academia </script><script>alert(1)</script> com turmas pequenas e avaliação gratuita."; });
  await build(t.slug);
  const ld = t.html().match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/)[1];
  assert.equal(JSON.parse(ld).description.includes("</script>"), true);
});

test("mensagem_do_whatsapp_usa_porcento_20_e_nao_mais", async () => {
  const t = cliente();
  await build(t.slug);
  const links = [...t.html().matchAll(/href="https:\/\/wa\.me\/[^"]*"/g)].map((m) => m[0]);
  assert.ok(links.every((l) => !l.includes("+") && l.includes("%20")));
});
