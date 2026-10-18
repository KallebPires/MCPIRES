// @ts-check
import { despublicar } from "../publicar/publicar.mjs";
import { erroUso } from "../erros.mjs";

export const descricao = "inversa de publicar: tira o site do ar (o JSON fica no git para republicar)";
export const uso = "despublicar <slug> [--preview] [--url URL]";

export async function executar(args) {
  const i = args.indexOf("--url");
  const url = i >= 0 ? args[i + 1] : null;
  const slug = args.find((a) => !a.startsWith("--") && a !== url);
  if (!slug) throw erroUso("informe o slug do cliente");
  const r = await despublicar({ slug, url, preview: args.includes("--preview") });
  return { ...r, texto: `ok: Worker ${r.worker} apagado${r.conferido ? ` e ${r.url} conferido fora do ar` : ""}` };
}
