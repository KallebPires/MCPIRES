// Copiado sem mudança de thiagopatzdorf/fabrica-de-sites:apps/sites/engine/heuristicas.mjs (2026-10-17).
// Heurísticas de design: medidas baratas e exatas, tiradas do DOM renderizado,
// e uma nota explicável a partir delas. É o "avaliador" da engine (ver
// FACTORY.md / CLAUDE.md da factory-cauteloso: cabe engine em todo domínio
// onde verificar é mais barato que gerar). Nenhuma medida aqui é gosto: cada
// desconto vem com o motivo e o número que o causou.
//
// medir(page, {largura}) roda no navegador e devolve números crus.
// pontuar(medidas) é pura: mesmas medidas, mesma nota, sempre.

/** Rola a página até o fim e volta, pra imagens lazy e conteúdo tardio
 *  entrarem na conta. Chamar antes de MEDIR_NO_NAVEGADOR. */
export async function preparar(page) {
  await page.evaluate(async () => {
    const passo = Math.max(300, window.innerHeight * 0.8);
    for (let y = 0; y < document.documentElement.scrollHeight; y += passo) { window.scrollTo(0, y); await new Promise((r) => setTimeout(r, 60)); }
    window.scrollTo(0, 0);
  });
  await page.waitForTimeout(500);
}

/** Executado dentro da página. Devolve só JSON serializável. */
export const MEDIR_NO_NAVEGADOR = `(() => {
  const W = window.innerWidth, H = window.innerHeight;
  const vis = (el) => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el); return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none"; };
  const textoEls = [...document.querySelectorAll("h1,h2,h3,h4,p,li,a,button,span,td,th,label,summary,figcaption,small,strong,em")].filter(vis).filter(e => (e.innerText || "").trim().length > 0);
  const q = (c) => { const m = c.match(/\\d+(\\.\\d+)?/g); if (!m) return c; return m.slice(0,3).map(n => Math.round(parseFloat(n) / 16) * 16).join(","); };
  const fontes = new Set(), coresTexto = new Set(), coresFundo = new Set();
  let textoPequeno = 0, linhasLongas = 0, sangria = 0;
  for (const el of textoEls) {
    const s = getComputedStyle(el);
    fontes.add(s.fontFamily.split(",")[0].replace(/["']/g, "").trim().toLowerCase());
    coresTexto.add(q(s.color));
    const fs = parseFloat(s.fontSize);
    if (fs < 12) textoPequeno++;
    const r = el.getBoundingClientRect();
    if (r.right > W + 1) sangria++;
    if (el.tagName === "P" && r.width / fs > 80 && (el.innerText || "").length > 120) linhasLongas++;
  }
  for (const el of [...document.querySelectorAll("body, body *")].filter(vis)) {
    const bg = getComputedStyle(el).backgroundColor;
    if (bg && !/rgba\\(\\s*0,\\s*0,\\s*0,\\s*0\\)/.test(bg)) coresFundo.add(q(bg));
  }
  const imgs = [...document.images];
  const imgsOk = imgs.filter(i => i.complete && i.naturalWidth > 0).length;
  const imgsSemAlt = imgs.filter(i => !(i.getAttribute("alt") || "").trim() && i.getAttribute("role") !== "presentation").length;
  const dobra = H;
  const ctaSel = 'a[class*="btn"],a[class*="cta"],a[class*="button"],button,[role="button"]';
  const ctas = [...document.querySelectorAll(ctaSel)].filter(vis);
  const ctaNaDobra = ctas.some(el => el.getBoundingClientRect().top < dobra);
  const fotoNoTopo = [...document.querySelectorAll("body *")].filter(vis).some(el => {
    const r = el.getBoundingClientRect(); if (r.top > 1000 || r.width * r.height < 40000) return false;
    if (el.tagName === "IMG") return el.naturalWidth > 0 && !/\\.svg/i.test(el.currentSrc || "");
    if (el.tagName === "VIDEO") return true;
    const bg = getComputedStyle(el).backgroundImage; return /url\\(/.test(bg) && !/\\.svg/i.test(bg);
  });
  const toques = W < 700 ? [...document.querySelectorAll("a,button,[role=button],input,select")].filter(vis).filter(el => { const r = el.getBoundingClientRect(); return r.height < 32 || r.width < 32; }).length : 0;
  const texto = document.body.innerText || "";
  const tem = (re) => re.test(texto);
  const acimaDobra = textoEls.filter(el => el.getBoundingClientRect().top < dobra).map(el => el.innerText).join(" ");
  return {
    largura: W, scrollWidth: document.documentElement.scrollWidth,
    h1: document.querySelectorAll("h1").length, h2: document.querySelectorAll("h2").length,
    secoes: document.querySelectorAll("section").length,
    imgs: imgs.length, imgsOk, imgsSemAlt,
    fontes: [...fontes], coresTexto: coresTexto.size, coresFundo: coresFundo.size,
    textoPequeno, linhasLongas, sangria, toquesPequenos: toques,
    ctas: ctas.length, ctaNaDobra, fotoNoTopo,
    palavras: texto.split(/\\s+/).filter(Boolean).length,
    palavrasAcimaDobra: acimaDobra.split(/\\s+/).filter(Boolean).length,
    tem: { preco: tem(/plano|pre[çc]o|pricing|R\\$/i), faq: tem(/perguntas|faq|d[úu]vidas/i), prova: tem(/depoimento|clientes|no ar|em produ[çc][ãa]o|testemunho|avalia[çc][õo]es/i), como: tem(/como funciona|passo/i), contato: tem(/whatsapp|fale|contato|come[çc]ar|entrar|assinar|comprar/i) },
    meta: { title: !!document.title.trim(), descricao: !!document.querySelector('meta[name="description"]')?.content, lang: !!document.documentElement.lang, viewport: !!document.querySelector('meta[name="viewport"]') },
  };
})()`;

/**
 * Nota de design 0..100 a partir das medidas de mobile e desktop e das
 * violações do axe. Devolve { nota, motivos:[{desconto, motivo}] }.
 */
export function pontuar({ mobile, desktop, axe = { critical: 0, serious: 0, moderate: 0, minor: 0 } }) {
  const motivos = [];
  const tira = (desconto, motivo) => { if (desconto > 0) motivos.push({ desconto, motivo }); };
  const m = mobile, d = desktop;
  tira(m.scrollWidth > m.largura + 1 ? 20 : 0, `rolagem horizontal no celular (${m.scrollWidth}px em ${m.largura}px)`);
  tira(d && d.scrollWidth > d.largura + 1 ? 8 : 0, d ? `rolagem horizontal no desktop (${d.scrollWidth}px em ${d.largura}px)` : "");
  tira(m.h1 !== 1 ? 8 : 0, `h1 deveria ser 1, tem ${m.h1}`);
  tira(!m.ctaNaDobra ? 10 : 0, "nenhum botão de ação visível na primeira tela do celular");
  tira(!m.fotoNoTopo && !(d && d.fotoNoTopo) ? 8 : 0, "sem foto ou vídeo de verdade no topo (só cor e texto)");
  tira(m.imgs - m.imgsOk > 0 ? Math.min(10, 5 * (m.imgs - m.imgsOk)) : 0, `${m.imgs - m.imgsOk} imagem(ns) quebrada(s)`);
  tira(Math.min(9, 3 * m.imgsSemAlt), `${m.imgsSemAlt} imagem(ns) sem alt`);
  tira(m.fontes.length > 3 ? 6 : 0, `${m.fontes.length} famílias de fonte (mais de 3): ${m.fontes.join(", ")}`);
  tira(m.coresTexto > 8 ? 4 : 0, `${m.coresTexto} cores de texto diferentes (mais de 8)`);
  tira(Math.min(8, m.toquesPequenos), `${m.toquesPequenos} alvo(s) de toque menor(es) que 32px`);
  tira(Math.min(6, m.textoPequeno), `${m.textoPequeno} texto(s) abaixo de 12px`);
  tira(Math.min(8, 2 * (d ? d.linhasLongas : 0)), d ? `${d.linhasLongas} parágrafo(s) com linha acima de 80 caracteres no desktop` : "");
  tira(Math.min(6, 2 * m.sangria), `${m.sangria} elemento(s) sangrando pra fora da tela`);
  for (const [k, v] of Object.entries(m.meta)) tira(v ? 0 : 3, `falta ${k === "descricao" ? "meta description" : k}`);
  for (const [k, v] of Object.entries(m.tem)) tira(v ? 0 : 3, `sem seção de ${({ preco: "preço/planos", faq: "dúvidas", prova: "prova/depoimento", como: "como funciona", contato: "contato/ação" })[k]}`);
  tira(Math.min(20, 4 * (axe.critical + axe.serious)), `${axe.critical + axe.serious} violação(ões) grave(s) de acessibilidade (axe)`);
  tira(Math.min(5, axe.moderate), `${axe.moderate} violação(ões) moderada(s) de acessibilidade (axe)`);
  const total = motivos.reduce((s, x) => s + x.desconto, 0);
  return { nota: Math.max(0, 100 - total), motivos: motivos.sort((a, b) => b.desconto - a.desconto) };
}

/** Nota final: design pesa mais, mas ninguém passa com Lighthouse ruim. */
export function notaFinal({ design, lighthouse }) {
  const lh = lighthouse || {};
  const a = lh.accessibility ?? design, p = lh.performance ?? design, b = lh["best-practices"] ?? design, s = lh.seo ?? design;
  return Math.round(0.35 * design + 0.25 * a + 0.2 * p + 0.1 * b + 0.1 * s);
}
