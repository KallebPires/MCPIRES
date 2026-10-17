import { test } from "node:test";
import assert from "node:assert/strict";
import { validar } from "../lib/schema/cliente.mjs";
import { copia } from "./ajuda.mjs";

const erros = (c, opts) => validar(c, opts).erros.join("\n");

test("exemplo_do_molde_e_valido", () => {
  const r = validar(copia(), { slugEsperado: "arena-exemplo" });
  assert.deepEqual(r.erros, []);
});

test("chave_desconhecida_e_recusada", () => {
  const c = copia(); c.marca.slogan = "x";
  assert.match(erros(c), /marca: chave\(s\) desconhecida\(s\): slogan/);
});

test("slug_diferente_do_arquivo_e_recusado", () => {
  assert.match(erros(copia(), { slugEsperado: "outro" }), /slug: deve ser igual ao nome do arquivo \(outro\)/);
});

test("whatsapp_sem_ddi_e_recusado", () => {
  const c = copia(); c.contato.whatsapp = "47999990000";
  assert.match(erros(c), /contato\.whatsapp: use DDI 55/);
});

test("whatsapp_com_mascara_e_recusado", () => {
  const c = copia(); c.contato.whatsapp = "+55 (47) 99999-0000";
  assert.match(erros(c), /contato\.whatsapp/);
});

test("cor_invalida_e_recusada", () => {
  const c = copia(); c.tema.cor_primaria = "verde";
  assert.match(erros(c), /tema\.cor_primaria: use hex/);
});

test("cor_sem_contraste_com_branco_e_recusada", () => {
  const c = copia(); c.tema.cor_primaria = "#9be7c4";
  assert.match(erros(c), /tema\.cor_primaria: texto branco sobre esta cor tem contraste .*escureça/);
});

test("dois_servicos_em_destaque_sao_recusados", () => {
  const c = copia(); c.servicos[1].destaque = true;
  assert.match(erros(c), /servicos: no máximo 1 serviço com destaque \(há 2\)/);
});

test("ativo_com_confirmar_pendente_e_recusado", () => {
  const c = copia(); c.status = "ativo"; c.confirmar = ["contato.whatsapp"];
  assert.match(erros(c), /confirmar: cliente ativo não pode ter dado a confirmar/);
});

test("foto_de_origem_desconhecida_sem_licenca_e_recusada", () => {
  const c = copia(); c.hero.foto.url = "https://exemplo.com/foto.jpg";
  assert.match(erros(c), /hero\.foto\.url: foto fora de/);
  c.hero.foto.licenca = "foto do próprio cliente, cedida por e-mail";
  assert.deepEqual(validar(c).erros, []);
});

test("foto_por_buscar_e_aceita_no_schema", () => {
  const c = copia(); c.sobre.foto = { busca: "gym interior" };
  assert.deepEqual(validar(c).erros, []);
});

test("fonte_fora_da_lista_e_recusada", () => {
  const c = copia(); c.tema.fonte = "Comic Sans";
  assert.match(erros(c), /tema\.fonte: valor fora da lista/);
});

test("erro_nao_repete_dado_do_cliente", () => {
  const c = copia();
  c.contato.whatsapp = "11 98765-4321";
  c.marca.uf = "XX-SEGREDO";
  c.marca.nome = 12345;
  const texto = erros(c);
  assert.doesNotMatch(texto, /98765/);
  assert.doesNotMatch(texto, /SEGREDO/);
  assert.doesNotMatch(texto, /12345/);
});
