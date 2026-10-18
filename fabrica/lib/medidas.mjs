// @ts-check
// Monta as medidas do mês de um cliente a partir do que o GitHub já registra:
// PRs de ajuste mergeados (branch ajuste/<slug>-<n>) e issues "Fora do ar: <slug>".
// Função pura sobre o JSON do "gh": testável sem rede.
import { limitesDoMes } from "./relatorio.mjs";

export const tituloQueda = (slug) => `Fora do ar: ${slug}`;

/** "Ajuste: [slug] — texto" vira "texto". Só tira o prefixo e o slug exatos: um
 *  padrão genérico de palavra cortaria letras de "sábado" (acento fora de [a-z]). */
export function limparTitulo(titulo, slug) {
  const semPrefixo = titulo.replace(/^Ajuste:\s*/i, "");
  const semSlug = semPrefixo.startsWith(slug) ? semPrefixo.slice(slug.length).replace(/^\s*[—:-]?\s*/, "") : semPrefixo;
  return semSlug.trim() || "Ajuste no site";
}

/**
 * @param {{ slug: string, mes: string,
 *           prs: {headRefName: string, mergedAt: string|null, title: string}[],
 *           issues: {title: string, createdAt: string, closedAt: string|null}[] }} e
 */
export function montarMedidas({ slug, mes, prs, issues }) {
  const [ini, fim] = limitesDoMes(mes);
  const noMes = (iso) => { const t = Date.parse(iso); return t >= ini && t < fim; };
  // Exato "ajuste/<slug>-<número da issue>": com startsWith, os ajustes de
  // "padaria-centro" entravam no relatório de "padaria". O schema só aceita
  // slug [a-z0-9-], então ele entra na regex sem escape.
  const ramo = new RegExp(`^ajuste/${slug}-\\d+$`);
  const ajustes = prs
    .filter((p) => p.mergedAt && ramo.test(p.headRefName) && noMes(p.mergedAt))
    .sort((a, b) => Date.parse(a.mergedAt) - Date.parse(b.mergedAt))
    .map((p) => ({ data: p.mergedAt.slice(0, 10), titulo: limparTitulo(p.title, slug) }));
  // Queda conta se encostou no mês: abriu antes do fim e (não fechou ou fechou depois do início).
  const incidentes = issues
    .filter((i) => i.title === tituloQueda(slug))
    .filter((i) => Date.parse(i.createdAt) < fim && (!i.closedAt || Date.parse(i.closedAt) >= ini))
    .map((i) => ({ abertura: i.createdAt, fechamento: i.closedAt, titulo: i.closedAt ? "Site fora do ar (resolvido)" : "Site fora do ar (em aberto)" }));
  return { ajustes, incidentes };
}
