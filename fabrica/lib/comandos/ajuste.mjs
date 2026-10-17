// @ts-check
import { readFileSync } from "node:fs";
import { lerAjuste } from "../briefing.mjs";
import { lerCliente, SLUG } from "../clientes.mjs";
import { erroDado, erroUso } from "../erros.mjs";

export const descricao = "lê o corpo de uma issue de ajuste e confere que o cliente existe e é válido";
export const uso = "ajuste <arquivo-do-corpo-da-issue>";

export async function executar(args) {
  const arq = args.find((a) => !a.startsWith("--"));
  if (!arq) throw erroUso("informe o arquivo com o corpo da issue");
  const a = lerAjuste(readFileSync(arq, "utf8"));
  if (!SLUG.test(a.slug)) throw erroDado("o campo \"Cliente (slug)\" não é um slug válido (ex.: clinica-fisio-acao)");
  if (a.pedido.length < 5) throw erroDado("o campo \"O que mudar\" está vazio");
  lerCliente(a.slug); // cliente tem de existir e estar válido antes de o agente mexer nele
  return { ...a, texto: a.slug };
}
