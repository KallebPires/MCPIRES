// @ts-check
import { readFileSync } from "node:fs";
import { montarMedidas } from "../medidas.mjs";
import { erroUso } from "../erros.mjs";

export const descricao = "monta as medidas do mês de um cliente a partir do JSON do gh (PRs e issues)";
export const uso = "medidas <slug> --mes AAAA-MM --prs prs.json --issues issues.json";

export async function executar(args) {
  const val = (n) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : null; };
  const [mes, prs, issues] = [val("--mes"), val("--prs"), val("--issues")];
  const slug = args.find((a) => !a.startsWith("--") && ![mes, prs, issues].includes(a));
  if (!slug || !mes || !prs || !issues) throw erroUso("uso: " + uso);
  const m = montarMedidas({ slug, mes, prs: JSON.parse(readFileSync(prs, "utf8")), issues: JSON.parse(readFileSync(issues, "utf8")) });
  return { ...m, texto: JSON.stringify(m) };
}
