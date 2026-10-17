// @ts-check
import { avaliar, markdown } from "../avaliador/avaliar.mjs";
import { erroUso } from "../erros.mjs";

export const descricao = "mede o site (heurísticas, axe, Lighthouse) e aprova ou reprova";
export const uso = "avaliar <slug> [--url URL] [--rapido] [--markdown]";

export async function executar(args) {
  const val = (n) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : null; };
  const url = val("--url");
  const slug = args.find((a) => !a.startsWith("--") && a !== url);
  if (!slug) throw erroUso("informe o slug do cliente");
  const r = await avaliar({ slug, url, rapido: args.includes("--rapido") });
  const texto = args.includes("--markdown")
    ? markdown(r)
    : [`${r.aprovado ? "aprovado" : "REPROVADO"}: ${slug} nota ${r.nota} hash ${r.hash} (${r.segundos}s)`,
       ...r.reprovacoes.map((x) => `  ✗ ${x.regra}: ${x.medido} (limite ${x.limite})`),
       ...r.avisos.map((x) => `  ! ${x.regra}: ${x.medido} (limite ${x.limite})`),
       `relatório: relatorios/${slug}/${r.hash}.json`].join("\n");
  return { ...r, texto, codigo: r.aprovado ? 0 : 1 };
}
