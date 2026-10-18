// @ts-check
import { readFileSync } from "node:fs";
import { gerarRelatorio } from "../relatorio.mjs";
import { erroUso } from "../erros.mjs";

export const descricao = "gera o relatório mensal do cliente a partir de um JSON de medidas";
export const uso = "relatorio <slug> --mes AAAA-MM [--dados medidas.json]";

export async function executar(args) {
  const val = (n) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : null; };
  const mes = val("--mes");
  const dadosArq = val("--dados");
  const slug = args.find((a) => !a.startsWith("--") && a !== mes && a !== dadosArq);
  if (!slug || !mes) throw erroUso("informe o slug e --mes AAAA-MM");
  const medidas = dadosArq ? JSON.parse(readFileSync(dadosArq, "utf8")) : {};
  const r = await gerarRelatorio({ ...medidas, slug, mes });
  return { arquivo: r.arquivo, texto: `ok: ${r.arquivo}` };
}
