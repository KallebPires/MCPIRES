// @ts-check
import { readFileSync, writeFileSync, existsSync, mkdirSync } from "node:fs";
import { join, dirname } from "node:path";
import { caminhos } from "../raiz.mjs";
import { arquivoCliente } from "../clientes.mjs";
import { erroUso } from "../erros.mjs";

export const descricao = "cria clientes/<slug>.json a partir do exemplo do molde";
export const uso = "novo <slug> [--molde servico-local]";

export async function executar(args) {
  const slug = args.find((a) => !a.startsWith("--"));
  if (!slug) throw erroUso("informe o slug do cliente");
  const i = args.indexOf("--molde");
  const molde = i >= 0 ? args[i + 1] : "servico-local";
  const destino = arquivoCliente(slug);
  if (existsSync(destino)) throw erroUso(`clientes/${slug}.json já existe`);
  const exemplo = join(caminhos().moldes, molde, "exemplo.json");
  if (!existsSync(exemplo)) throw erroUso(`molde desconhecido: ${molde}`);
  const c = JSON.parse(readFileSync(exemplo, "utf8"));
  c.slug = slug;
  c.status = "rascunho";
  // Tudo veio do exemplo: nada disso é do cliente até alguém confirmar.
  c.confirmar = ["marca", "contato", "hero", "sobre", "servicos", "diferenciais", "faq"];
  mkdirSync(dirname(destino), { recursive: true });
  writeFileSync(destino, JSON.stringify(c, null, 2) + "\n");
  return { criado: `clientes/${slug}.json`, texto: `ok: clientes/${slug}.json criado a partir de ${molde} (status rascunho)` };
}
