// @ts-check
// Quais clientes um conjunto de mudanças afeta (SPEC §7.2). Mudou o molde ou o
// motor: todos, porque o molde é de todos. Mudou clientes/x.json: só x.
// Uma regra só, usada pelo CI de PR e pelo deploy (antes era shell duplicado).
import { execFileSync } from "node:child_process";
import { listarSlugs } from "../clientes.mjs";
import { erroUso } from "../erros.mjs";

export const descricao = "lista os clientes afetados pelas mudanças desde um commit";
export const uso = "afetados --base <commit> | --arquivos a,b,c";

export function afetadosPor(arquivos, todos) {
  const relativos = arquivos.map((a) => a.replace(/^fabrica\//, ""));
  if (relativos.some((a) => /^(moldes|lib|bin)\//.test(a) || a === "package.json" || a === "package-lock.json")) return todos;
  const slugs = relativos.map((a) => /^clientes\/([a-z0-9-]+)\.json$/.exec(a)?.[1]).filter(Boolean);
  return [...new Set(slugs)].sort();
}

export async function executar(args) {
  const val = (n) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : null; };
  let arquivos;
  if (val("--arquivos") !== null) arquivos = val("--arquivos").split(",").filter(Boolean);
  else if (val("--base")) {
    arquivos = execFileSync("git", ["diff", "--name-only", val("--base"), "HEAD", "--", "."], { encoding: "utf8" })
      .split("\n").filter(Boolean).map((a) => a.replace(/^fabrica\//, ""));
    // git diff dentro de fabrica/ devolve caminhos a partir da raiz do repositório.
  } else throw erroUso("informe --base <commit> ou --arquivos a,b,c");
  const slugs = afetadosPor(arquivos, listarSlugs());
  return { slugs, texto: slugs.join(" ") };
}
