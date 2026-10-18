#!/usr/bin/env node
// @ts-check
// CLI única da Fábrica de Sites (SPEC §5). Cada subcomando mora em
// lib/comandos/<nome>.mjs e exporta { descricao, uso, executar }.
import { readdirSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { RAIZ_PACOTE } from "../lib/raiz.mjs";
import { ErroFabrica, CODIGOS } from "../lib/erros.mjs";

const pastaComandos = join(RAIZ_PACOTE, "lib", "comandos");
const nomes = readdirSync(pastaComandos).filter((f) => f.endsWith(".mjs")).map((f) => f.slice(0, -4)).sort();

async function carregar(nome) {
  return import(pathToFileURL(join(pastaComandos, `${nome}.mjs`)).href);
}

async function ajuda() {
  const linhas = ["uso: fabrica <comando> [argumentos] [--json]", "", "comandos:"];
  for (const n of nomes) {
    const c = await carregar(n);
    linhas.push(`  ${c.uso.padEnd(44)} ${c.descricao}`);
  }
  linhas.push("", "códigos de saída: 0 ok · 1 dado do cliente · 2 uso · 3 ambiente · 4 externo");
  return linhas.join("\n");
}

async function principal(argv) {
  const json = argv.includes("--json");
  const args = argv.filter((a) => a !== "--json");
  const [nome, ...resto] = args;
  if (!nome || nome === "--help" || nome === "-h" || nome === "ajuda") {
    console.log(await ajuda());
    return CODIGOS.ok;
  }
  if (!nomes.includes(nome)) {
    console.error(`comando desconhecido: ${nome}. Veja "fabrica --help".`);
    return CODIGOS.uso;
  }
  const comando = await carregar(nome);
  try {
    const resultado = await comando.executar(resto, { json });
    if (resultado !== undefined) {
      if (json) console.log(JSON.stringify(resultado, null, 2));
      else if (typeof resultado === "string") console.log(resultado);
      else if (resultado.texto) console.log(resultado.texto);
    }
    return resultado?.codigo ?? CODIGOS.ok;
  } catch (e) {
    if (e instanceof ErroFabrica) {
      if (json) console.log(JSON.stringify({ erro: e.tipo, mensagem: e.message, detalhes: e.detalhes }, null, 2));
      else console.error([`erro (${e.tipo}): ${e.message}`, ...e.detalhes.map((d) => `  - ${d}`)].join("\n"));
      return e.codigo;
    }
    throw e;
  }
}

process.exitCode = await principal(process.argv.slice(2));
