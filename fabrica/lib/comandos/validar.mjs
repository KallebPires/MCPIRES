// @ts-check
import { lerArquivo, lerCliente, slugsDosArgs } from "../clientes.mjs";
import { erroUso } from "../erros.mjs";

export const descricao = "confere o JSON do cliente contra o schema";
export const uso = "validar <slug|--todos|--arquivo caminho>";

export async function executar(args) {
  const i = args.indexOf("--arquivo");
  if (i >= 0) {
    const caminho = args[i + 1];
    if (!caminho) throw erroUso("--arquivo precisa de um caminho");
    // Arquivo avulso (ex.: o exemplo do molde) valida contra o slug declarado nele.
    const c = lerArquivo(caminho, null);
    return { validos: [c.slug], texto: `ok: ${caminho} (${c.slug})` };
  }
  const slugs = slugsDosArgs(args);
  for (const s of slugs) lerCliente(s);
  return { validos: slugs, texto: slugs.map((s) => `ok: clientes/${s}.json`).join("\n") || "nenhum cliente" };
}
