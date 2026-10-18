// @ts-check
import { publicar } from "../publicar/publicar.mjs";
import { erroUso } from "../erros.mjs";

export const descricao = "publica dist/<slug>/ na Cloudflare e confere que a URL serve este build";
export const uso = "publicar <slug> [--preview]";

export async function executar(args) {
  const slug = args.find((a) => !a.startsWith("--"));
  if (!slug) throw erroUso("informe o slug do cliente");
  const r = await publicar({ slug, preview: args.includes("--preview") });
  return { ...r, texto: `ok: ${r.preview ? "prévia" : "no ar"} em ${r.url} (hash ${r.hash}, conferido em ${r.tentativas} tentativa(s))` };
}
