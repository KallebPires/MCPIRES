// @ts-check
// Captura de tela de uma URL com o mesmo navegador do avaliador (rede.mjs: o
// Chromium sai pela rede do Node, o que funciona atrás de proxy). É o "olho"
// da ferramenta navegar do MCP: ver a tela antes de propor mudança nela.
import { mkdirSync } from "node:fs";
import { dirname } from "node:path";
import { navegador } from "../avaliador/rede.mjs";
import { erroAmbiente, erroExterno, erroUso } from "../erros.mjs";

export const descricao = "tira captura de tela de uma URL (PNG) e devolve título e status";
export const uso = "foto <url> --saida arquivo.png [--largura 390] [--altura 844] [--pagina-inteira]";

export async function executar(args) {
  const val = (n) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : null; };
  const saida = val("--saida");
  const largura = Number(val("--largura") ?? 390);
  const altura = Number(val("--altura") ?? 844);
  const url = args.find((a) => /^https?:\/\//.test(a));
  if (!url || !saida) throw erroUso("informe uma URL http(s) e --saida arquivo.png");
  if (!(largura >= 320 && largura <= 2560 && altura >= 320 && altura <= 4000)) throw erroUso("largura entre 320 e 2560, altura entre 320 e 4000");
  let nav;
  try { nav = await navegador(); } catch (e) { throw erroAmbiente("não consegui abrir o Chromium", [String(e).split("\n")[0]]); }
  try {
    const page = await nav.pagina({ largura, altura });
    const r = await page.goto(url, { waitUntil: "load", timeout: 60000 }).catch((e) => { throw erroExterno(`não abriu ${url}`, [String(e).split("\n")[0]]); });
    await page.waitForTimeout(800);
    mkdirSync(dirname(saida), { recursive: true });
    await page.screenshot({ path: saida, fullPage: args.includes("--pagina-inteira") });
    const titulo = await page.title();
    return { url, status: r?.status() ?? null, titulo, arquivo: saida, largura, altura, texto: `ok: ${saida} (${r?.status()}) ${titulo}` };
  } finally {
    await nav.fechar();
  }
}
