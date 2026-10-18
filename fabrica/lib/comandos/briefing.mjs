// @ts-check
import { readFileSync } from "node:fs";
import { lerBriefing } from "../briefing.mjs";
import { erroDado, erroUso } from "../erros.mjs";

export const descricao = "lê o corpo de uma issue de pedido de site e devolve slug e campos";
export const uso = "briefing <arquivo-do-corpo-da-issue>";

export async function executar(args) {
  const arq = args.find((a) => !a.startsWith("--"));
  if (!arq) throw erroUso("informe o arquivo com o corpo da issue");
  const b = lerBriefing(readFileSync(arq, "utf8"));
  if (b.faltando.length) throw erroDado("pedido incompleto", b.faltando.map((k) => `falta o campo ${k}`));
  if (!b.slug) throw erroDado("o nome do negócio não gera um slug válido (mínimo 3 letras ou números)");
  return { ...b, texto: b.slug };
}
