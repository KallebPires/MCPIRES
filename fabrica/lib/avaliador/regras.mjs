// @ts-check
// Regras duras (reprovam) e avisos (só informam) da SPEC §6. Função pura sobre
// as medidas, sem navegador: o que decide se um site vai ao ar tem de ser
// testável em milissegundos e dar o mesmo veredito para as mesmas medidas.

export const LIMITES = Object.freeze({
  notaDesignMinima: 70,
  notaDesignAviso: 85,
  clsMaximo: 0.1,
  performanceAviso: 0.9,
  lcpAvisoMs: 2500,
});

/**
 * @param {{
 *   mobile: any, desktop: any, axe: { critical: number, serious: number, moderate: number, minor: number },
 *   extras: { alturaTela: number, waNumeros: string[], waTotal: number, waMenorTopo: number|null, hashPagina: string|null },
 *   design: { nota: number },
 *   esperado: { whatsapp?: string, hash?: string|null },
 *   lighthouse?: { cls?: number, lcp_ms?: number, performance?: number } | null,
 * }} m
 */
export function aplicarRegras(m) {
  const reprovacoes = [];
  const avisos = [];
  const reprova = (regra, medido, limite) => reprovacoes.push({ regra, medido, limite });
  const avisa = (regra, medido, limite, unidade) => avisos.push({ regra, medido, limite, ...(unidade ? { unidade } : {}) });
  const { mobile: mo, desktop: de, axe, extras: ex, esperado, lighthouse: lh } = m;

  if (mo.scrollWidth > mo.largura + 1) reprova("rolagem_horizontal_celular", `${mo.scrollWidth} px em tela de ${mo.largura} px`, `≤ ${mo.largura + 1} px`);
  if (mo.h1 !== 1) reprova("um_h1", `${mo.h1} <h1>`, "exatamente 1");
  if (ex.waMenorTopo === null) reprova("acao_na_primeira_tela", "nenhum link wa.me visível", `wa.me visível acima de ${ex.alturaTela} px`);
  else if (ex.waMenorTopo > ex.alturaTela) reprova("acao_na_primeira_tela", `wa.me mais alto em ${ex.waMenorTopo} px`, `≤ ${ex.alturaTela} px`);
  if (esperado.whatsapp) {
    const errados = ex.waNumeros.filter((n) => n !== esperado.whatsapp);
    if (errados.length) reprova("whatsapp_correto", `${errados.length} número(s) diferente(s) do cliente`, "todo wa.me igual a contato.whatsapp");
  }
  const quebradas = mo.imgs - mo.imgsOk;
  if (quebradas > 0) reprova("imagens_quebradas", quebradas, 0);
  if (mo.imgsSemAlt > 0) reprova("imagem_sem_alt", mo.imgsSemAlt, 0);
  const graves = axe.critical + axe.serious;
  if (graves > 0) reprova("acessibilidade_grave", `${graves} violação(ões) critical/serious no axe`, 0);
  const faltando = Object.entries(mo.meta).filter(([, v]) => !v).map(([k]) => k);
  if (faltando.length) reprova("metadados", `faltam: ${faltando.join(", ")}`, "title, descricao, lang, viewport");
  if (esperado.hash && ex.hashPagina !== esperado.hash) reprova("hash_do_build", ex.hashPagina ?? "ausente", esperado.hash);
  const errosJs = (mo.errosJs ?? 0) + (de?.errosJs ?? 0);
  if (errosJs > 0) reprova("erros_javascript", errosJs, 0);
  if (m.design.nota < LIMITES.notaDesignMinima) reprova("nota_design", m.design.nota, `≥ ${LIMITES.notaDesignMinima}`);
  if (lh?.cls != null && lh.cls > LIMITES.clsMaximo) reprova("estabilidade_visual_cls", lh.cls, `≤ ${LIMITES.clsMaximo}`);

  if (lh?.performance != null && lh.performance < LIMITES.performanceAviso) avisa("performance", lh.performance, LIMITES.performanceAviso);
  if (lh?.lcp_ms != null && lh.lcp_ms > LIMITES.lcpAvisoMs) avisa("lcp", Math.round(lh.lcp_ms), LIMITES.lcpAvisoMs, "ms");
  if (m.design.nota < LIMITES.notaDesignAviso) avisa("nota_design", m.design.nota, LIMITES.notaDesignAviso);
  if (mo.toquesPequenos > 0) avisa("alvos_de_toque_pequenos", mo.toquesPequenos, 0);
  if (mo.textoPequeno > 0) avisa("texto_abaixo_de_12px", mo.textoPequeno, 0);
  if (de && de.linhasLongas > 0) avisa("linha_longa_desktop", de.linhasLongas, 0);

  return { aprovado: reprovacoes.length === 0, reprovacoes, avisos };
}
