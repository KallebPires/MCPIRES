// @ts-check
import { build } from "../build.mjs";
import { slugsDosArgs } from "../clientes.mjs";

export const descricao = "gera dist/<slug>/ a partir do JSON e do molde";
export const uso = "build <slug|--todos>";

export async function executar(args) {
  const feitos = [];
  for (const s of slugsDosArgs(args)) feitos.push(await build(s));
  return { builds: feitos, texto: feitos.map((b) => `ok: dist/${b.slug}/index.html  hash ${b.hash}`).join("\n") || "nenhum cliente" };
}
