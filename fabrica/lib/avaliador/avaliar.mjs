// @ts-check
// Orquestra o avaliador (SPEC §6): heurísticas do DOM + axe-core + Lighthouse,
// sem modelo de IA. Mede o build local (dist/<slug>/) ou uma URL publicada e
// grava relatorios/<slug>/<hash>.json com cada reprovação e o número que a causou.
import { readFileSync, writeFileSync, mkdirSync, existsSync } from "node:fs";
import { join } from "node:path";
import { createRequire } from "node:module";
import { caminhos } from "../raiz.mjs";
import { lerCliente } from "../clientes.mjs";
import { registrar } from "../metricas.mjs";
import { erroUso, erroAmbiente, erroExterno } from "../erros.mjs";
import { navegador, servidor, CHROMIUM } from "./rede.mjs";
import { MEDIR_NO_NAVEGADOR, pontuar, notaFinal, preparar } from "./heuristicas.mjs";
import { MEDIR_EXTRAS } from "./extras.mjs";
import { aplicarRegras } from "./regras.mjs";

const AXE = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");

function hashDoArquivo(arquivo) {
  return /<meta name="fabrica-build" content="([0-9a-f]+)">/.exec(readFileSync(arquivo, "utf8"))?.[1] ?? null;
}

async function medir(nav, url) {
  const out = /** @type {any} */ ({});
  for (const [nome, largura, altura] of [["mobile", 390, 844], ["desktop", 1280, 900]]) {
    const page = await nav.pagina({ largura, altura });
    const erros = [];
    page.on("pageerror", (e) => erros.push(String(e).split("\n")[0]));
    const r = await page.goto(url, { waitUntil: "load", timeout: 90000 });
    if (!r || r.status() >= 400) throw erroExterno(`a página respondeu ${r?.status() ?? "sem resposta"} em ${url}`);
    // O preparar() da referência rola rápido e volta ao topo antes de o navegador
    // pedir as fotos lazy; elas eram medidas como "quebradas". Rola devagar,
    // espera cada imagem terminar e só então mede.
    await page.evaluate(async () => {
      for (let y = 0; y < document.documentElement.scrollHeight; y += 400) { window.scrollTo(0, y); await new Promise((ok) => setTimeout(ok, 120)); }
    });
    await page.waitForFunction(() => [...document.images].every((i) => i.complete), null, { timeout: 15000 }).catch(() => {});
    await preparar(page);
    out[nome] = await page.evaluate(MEDIR_NO_NAVEGADOR);
    out[nome].errosJs = erros.length;
    out[nome].falhasDeRede = page.falhasDeRede.length;
    if (nome === "mobile") {
      await page.evaluate(() => window.scrollTo(0, 0));
      out.extras = await page.evaluate(MEDIR_EXTRAS);
      await page.addScriptTag({ content: AXE });
      const v = await page.evaluate(async () => (await /** @type {any} */ (window).axe.run(document, { resultTypes: ["violations"] })).violations.map((x) => ({ id: x.id, impact: x.impact, nos: x.nodes.length, ajuda: x.help })));
      const axe = { critical: 0, serious: 0, moderate: 0, minor: 0, itens: v };
      for (const x of v) axe[x.impact] = (axe[x.impact] || 0) + 1;
      out.axe = axe;
    }
    await page.context().close();
  }
  return out;
}

const mediana = (xs) => { const s = xs.filter((x) => x != null).sort((a, b) => a - b); return s.length ? s[Math.floor((s.length - 1) / 2)] : null; };

async function esperarPorta(porta) {
  const { Agent, fetch } = await import("undici");
  const local = new Agent();
  for (let i = 0; i < 50; i++) {
    try { if ((await fetch(`http://127.0.0.1:${porta}/json/version`, { dispatcher: local })).ok) return; } catch {}
    await new Promise((ok) => setTimeout(ok, 100));
  }
  throw erroAmbiente(`o Chromium não abriu a porta de depuração ${porta} em 5 s`);
}

// Uma corrida de Lighthouse oscila demais para virar bloqueio (já travou PR sem
// defeito real na referência): 3 corridas e a mediana de cada métrica.
async function lighthouse(url, corridas) {
  const { default: lh } = await import("lighthouse");
  const { chromium } = await import("playwright");
  const res = [];
  for (let i = 0; i < corridas; i++) {
    const porta = 9222 + Math.floor(Math.random() * 500);
    const b = await chromium.launch({ executablePath: CHROMIUM, args: [`--remote-debugging-port=${porta}`] });
    try {
      await esperarPorta(porta);
      const r = await lh(url, { port: porta, output: "json", logLevel: "silent", onlyCategories: ["performance", "accessibility", "best-practices", "seo"], formFactor: "mobile", screenEmulation: { mobile: true, width: 390, height: 844, deviceScaleFactor: 2, disabled: false } });
      const c = r.lhr.categories, a = r.lhr.audits;
      res.push({ performance: c.performance?.score, accessibility: c.accessibility?.score, "best-practices": c["best-practices"]?.score, seo: c.seo?.score, cls: a["cumulative-layout-shift"]?.numericValue, lcp_ms: a["largest-contentful-paint"]?.numericValue });
    } finally { await b.close(); }
  }
  const campos = ["performance", "accessibility", "best-practices", "seo", "cls", "lcp_ms"];
  return { ...Object.fromEntries(campos.map((k) => [k, mediana(res.map((r) => r[k]))])), corridas: res.length };
}

/**
 * @param {{ slug: string, url?: string|null, rapido?: boolean, corridas?: number, hash?: string|null }} o
 */
export async function avaliar({ slug, url = null, rapido = false, corridas = 3, hash = null }) {
  const cliente = lerCliente(slug);
  const { dist, relatorios } = caminhos();
  let srv = null, alvo = url, hashEsperado = hash;
  if (!url) {
    const arquivo = join(dist, slug, "index.html");
    if (!existsSync(arquivo)) throw erroUso(`dist/${slug}/index.html não existe; rode "fabrica build ${slug}" antes`);
    hashEsperado = hashDoArquivo(arquivo);
    // Servidor local que repassa fotos e fontes pelo Node: o Chromium não
    // precisa de rede própria (atrás de proxy ele às vezes não tem).
    srv = await servidor(dist);
    alvo = `${srv.url}/${slug}/`;
  }
  const inicio = Date.now();
  let nav;
  try {
    nav = await navegador();
  } catch (e) {
    if (srv) await srv.fechar();
    throw erroAmbiente("não consegui abrir o Chromium; defina FABRICA_CHROMIUM ou rode \"npx playwright install chromium\"", [String(e).split("\n")[0]]);
  }
  try {
    const medidas = await medir(nav, alvo);
    const design = pontuar({ mobile: medidas.mobile, desktop: medidas.desktop, axe: medidas.axe });
    const lh = rapido ? null : await lighthouse(alvo, corridas);
    const regras = aplicarRegras({ ...medidas, design, esperado: { whatsapp: cliente.contato.whatsapp, hash: hashEsperado }, lighthouse: lh });
    const relatorio = {
      slug,
      url: url ?? `dist/${slug}/`,
      hash: medidas.extras.hashPagina ?? "sem-hash",
      aprovado: regras.aprovado,
      nota: design.nota,
      nota_final: notaFinal({ design: design.nota, lighthouse: lh ? Object.fromEntries(["performance", "accessibility", "best-practices", "seo"].map((k) => [k, lh[k] == null ? null : Math.round(lh[k] * 100)])) : null }),
      reprovacoes: regras.reprovacoes,
      avisos: regras.avisos,
      motivos_nota: design.motivos,
      lighthouse: lh,
      axe: { critical: medidas.axe.critical, serious: medidas.axe.serious, moderate: medidas.axe.moderate, minor: medidas.axe.minor, itens: medidas.axe.itens },
      segundos: Math.round((Date.now() - inicio) / 1000),
    };
    mkdirSync(join(relatorios, slug), { recursive: true });
    writeFileSync(join(relatorios, slug, `${relatorio.hash}.json`), JSON.stringify(relatorio, null, 2) + "\n");
    registrar("avaliacao", slug, { hash: relatorio.hash, aprovado: relatorio.aprovado, nota: relatorio.nota });
    return relatorio;
  } finally {
    await nav.fechar();
    if (srv) await srv.fechar();
  }
}

/** Resumo em Markdown para o comentário do PR. */
export function markdown(r) {
  const linhas = [`### ${r.aprovado ? "✅ Aprovado" : "❌ Reprovado"} · ${r.slug} · nota ${r.nota} · hash \`${r.hash}\``];
  if (r.reprovacoes.length) {
    linhas.push("", "| Regra que reprovou | Medido | Limite |", "| --- | --- | --- |", ...r.reprovacoes.map((x) => `| ${x.regra} | ${x.medido} | ${x.limite} |`));
  }
  if (r.avisos.length) {
    linhas.push("", "| Aviso | Medido | Limite |", "| --- | --- | --- |", ...r.avisos.map((x) => `| ${x.regra} | ${x.medido}${x.unidade ? ` ${x.unidade}` : ""} | ${x.limite} |`));
  }
  if (r.lighthouse) {
    const l = r.lighthouse;
    linhas.push("", `Lighthouse (mediana de ${l.corridas}): performance ${l.performance} · acessibilidade ${l.accessibility} · boas práticas ${l["best-practices"]} · SEO ${l.seo} · CLS ${l.cls?.toFixed?.(3)} · LCP ${Math.round(l.lcp_ms ?? 0)} ms`);
  }
  if (r.motivos_nota.length) linhas.push("", "Descontos na nota: " + r.motivos_nota.map((m) => `−${m.desconto} ${m.motivo}`).join("; "));
  return linhas.join("\n");
}
