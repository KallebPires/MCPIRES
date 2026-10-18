// @ts-check
import { readFileSync, readdirSync, existsSync } from "node:fs";
import { join, basename } from "node:path";
import { caminhos } from "./raiz.mjs";
import { validar } from "./schema/cliente.mjs";
import { erroDado, erroUso } from "./erros.mjs";

export const SLUG = /^[a-z0-9]+(-[a-z0-9]+)*$/;

export function arquivoCliente(slug) {
  if (!SLUG.test(slug)) throw erroUso(`slug inválido: use só letras minúsculas, números e hífen`);
  return join(caminhos().clientes, `${slug}.json`);
}

export function listarSlugs() {
  const pasta = caminhos().clientes;
  if (!existsSync(pasta)) return [];
  return readdirSync(pasta).filter((f) => f.endsWith(".json")).map((f) => f.slice(0, -5)).sort();
}

/** Lê e valida um arquivo de cliente. Lança erro de dado com a lista de problemas. */
export function lerArquivo(caminho, slugEsperado = basename(caminho, ".json")) {
  if (!existsSync(caminho)) throw erroUso(`arquivo não encontrado: ${caminho}`);
  let dados;
  try {
    dados = JSON.parse(readFileSync(caminho, "utf8"));
  } catch (e) {
    // Só a posição do erro: a mensagem do JSON.parse pode citar trecho do conteúdo.
    const pos = /position (\d+)/.exec(String(e))?.[1];
    throw erroDado(`${basename(caminho)} não é JSON válido${pos ? ` (perto do caractere ${pos})` : ""}`);
  }
  const r = validar(dados, { slugEsperado });
  if (!r.ok) throw erroDado(`${basename(caminho)} não passou no schema (${r.erros.length} problema(s))`, r.erros);
  return r.cliente;
}

export const lerCliente = (slug) => lerArquivo(arquivoCliente(slug), slug);

/** Slugs a partir dos argumentos: <slug> ou --todos. */
export function slugsDosArgs(args) {
  if (args.includes("--todos")) return listarSlugs();
  const slugs = args.filter((a) => !a.startsWith("--"));
  if (slugs.length === 0) throw erroUso("informe um slug ou --todos");
  return slugs;
}
