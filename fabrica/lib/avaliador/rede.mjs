// Copiado de thiagopatzdorf/fabrica-de-sites:apps/sites/engine/rede.mjs (2026-10-17). Única mudança: FABRICA_CHROMIUM.
// Rede da engine: um jeito só de sair pra internet, usado por avaliar,
// mercado e variar.
//
// Por que existe: o Chromium desta bancada nem sempre consegue sair pela
// proxy do ambiente (o túnel fecha no handshake TLS), mas o fetch do Node
// sai. Então o navegador NÃO tem rede própria: toda requisição da página é
// interceptada e atendida pelo Node. Vale igual numa máquina sem proxy
// (o fetch vai direto) e numa com proxy (HTTPS_PROXY + CA em
// NODE_EXTRA_CA_CERTS ou /root/.ccr/ca-bundle.crt).
//
// Duas portas de entrada:
//   navegador()  -> Chromium com rota "tudo pelo Node"; abre qualquer site.
//   servidor()   -> HTTP local que serve a raiz do repo e, em /_ext/<b64>,
//                   busca recursos externos pelo Node e reescreve HTML/CSS
//                   pra que fontes e fotos carreguem sem rede no Chromium.
//                   É o que o Lighthouse usa (ele dirige o próprio Chromium
//                   e não aceita rota do Playwright).
import { readFileSync, existsSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { join, extname, normalize } from "node:path";
import { Agent, ProxyAgent, fetch as ufetch } from "undici";
import { chromium } from "playwright";

export const CHROMIUM = process.env.CHROMIUM_BIN || process.env.FABRICA_CHROMIUM
  || (existsSync("/opt/pw-browsers/chromium-1194/chrome-linux/chrome") ? "/opt/pw-browsers/chromium-1194/chrome-linux/chrome" : undefined);

const UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36 prototipos-engine";

// Nunca setGlobalDispatcher: isso mandaria TODO fetch do processo pela
// proxy, inclusive o do puppeteer dentro do Lighthouse falando com o
// Chromium em 127.0.0.1 (deu 502 Bad Gateway antes deste comentário).
let agenteProxy = null, agenteProxyPronto = false;
function prepararDispatcher() {
  if (agenteProxyPronto) return;
  agenteProxyPronto = true;
  const proxy = process.env.HTTPS_PROXY || process.env.https_proxy;
  if (!proxy) return;
  const caPath = process.env.NODE_EXTRA_CA_CERTS || "/root/.ccr/ca-bundle.crt";
  const ca = existsSync(caPath) ? readFileSync(caPath, "utf8") : undefined;
  agenteProxy = new ProxyAgent({ uri: proxy, requestTls: ca ? { ca } : undefined });
}

/** fetch que respeita a proxy do ambiente. Mesma assinatura do fetch. */
const local = new Agent();
const ehLocal = (url) => /^https?:\/\/(127\.0\.0\.1|localhost|\[::1\])(:|\/|$)/.test(url);
export async function buscar(url, init = {}) {
  prepararDispatcher();
  const headers = { "user-agent": UA, "accept-language": "pt-BR,pt;q=0.9,en;q=0.8", ...(init.headers || {}) };
  // Servidor local nunca passa pela proxy; o resto passa, se houver proxy.
  const dispatcher = ehLocal(url) || !agenteProxy ? local : agenteProxy;
  return ufetch(url, { redirect: "follow", ...init, headers, dispatcher });
}

const SEM_REPASSE = new Set(["content-encoding", "content-length", "transfer-encoding", "connection", "keep-alive", "set-cookie", "content-security-policy", "strict-transport-security"]);

/**
 * Chromium cuja rede é o Node. Retorna { browser, pagina(opts) }.
 * pagina({ largura, altura, auth }) -> Playwright Page com a rota já ligada.
 */
export async function navegador(opts = {}) {
  const browser = await chromium.launch({ executablePath: CHROMIUM, headless: true, ...opts });
  async function pagina({ largura = 390, altura = 844, auth = null, mobile = largura < 700 } = {}) {
    const ctx = await browser.newContext({
      viewport: { width: largura, height: altura },
      deviceScaleFactor: mobile ? 2 : 1,
      isMobile: mobile,
      hasTouch: mobile,
      userAgent: UA,
      locale: "pt-BR",
    });
    const page = await ctx.newPage();
    const falhas = [];
    await page.route("**/*", async (route) => {
      const req = route.request();
      const url = req.url();
      if (url.startsWith("data:") || url.startsWith("blob:")) return route.continue();
      try {
        const headers = { accept: req.headers()["accept"] || "*/*" };
        if (auth && new URL(url).host === auth.host) headers.authorization = "Basic " + Buffer.from(`${auth.usuario}:${auth.senha}`).toString("base64");
        const r = await buscar(url, { method: req.method(), headers, body: req.postDataBuffer() ?? undefined });
        const body = Buffer.from(await r.arrayBuffer());
        const h = {};
        r.headers.forEach((v, k) => { if (!SEM_REPASSE.has(k)) h[k] = v; });
        await route.fulfill({ status: r.status, headers: h, body });
      } catch (e) {
        falhas.push({ url, erro: String(e).split("\n")[0] });
        await route.abort().catch(() => {});
      }
    });
    page.falhasDeRede = falhas;
    return page;
  }
  return { browser, pagina, fechar: () => browser.close() };
}

const MIME = { ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8", ".json": "application/json", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".svg": "image/svg+xml", ".webp": "image/webp", ".ico": "image/x-icon", ".woff2": "font/woff2", ".woff": "font/woff" };

const b64u = (s) => Buffer.from(s).toString("base64url");
const unb64u = (s) => Buffer.from(s, "base64url").toString();

/** Reescreve URLs absolutas https:// de um HTML ou CSS pra passar por /_ext/. */
export function reescrever(texto, tipo) {
  const ext = (u) => `/_ext/${b64u(u)}`;
  if (tipo === "css") return texto.replace(/url\((['"]?)(https?:\/\/[^'")]+)\1\)/g, (_, q, u) => `url(${q}${ext(u)}${q})`);
  return texto
    .replace(/\b(src|href|poster)=(["'])(https?:\/\/[^"']+)\2/g, (_, a, q, u) => `${a}=${q}${ext(u)}${q}`)
    .replace(/url\((['"]?)(https?:\/\/[^'")]+)\1\)/g, (_, q, u) => `url(${q}${ext(u)}${q})`)
    .replace(/\bsrcset=(["'])([^"']+)\1/g, (_, q, v) => `srcset=${q}${v.replace(/https?:\/\/[^\s,]+/g, (u) => ext(u))}${q}`);
}

/**
 * Servidor local da raiz do repo com repasse de recursos externos.
 * Retorna { url, fechar }. Páginas HTML e CSS locais/externos saem
 * reescritos pra que tudo carregue sem o Chromium ter rede.
 */
export async function servidor(raiz, { porta = 0 } = {}) {
  const cache = new Map();
  const srv = createServer(async (req, res) => {
    try {
      const u = new URL(req.url, "http://x");
      if (u.pathname.startsWith("/_ext/")) {
        const alvo = unb64u(u.pathname.slice(6));
        let entrada = cache.get(alvo);
        if (!entrada) {
          const r = await buscar(alvo, { headers: { accept: req.headers.accept || "*/*" } });
          let body = Buffer.from(await r.arrayBuffer());
          const ct = r.headers.get("content-type") || "application/octet-stream";
          if (ct.startsWith("text/css")) body = Buffer.from(reescrever(body.toString("utf8"), "css"));
          entrada = { status: r.status, ct, body };
          cache.set(alvo, entrada);
        }
        res.writeHead(entrada.status, { "content-type": entrada.ct, "cache-control": "public, max-age=600" });
        return res.end(entrada.body);
      }
      let caminho = normalize(decodeURIComponent(u.pathname));
      if (caminho.endsWith("/")) caminho += "index.html";
      const arq = join(raiz, caminho);
      if (!arq.startsWith(raiz) || !existsSync(arq) || statSync(arq).isDirectory()) { res.writeHead(404); return res.end("nao encontrado"); }
      const ext = extname(arq).toLowerCase();
      let body = readFileSync(arq);
      if (ext === ".html") body = Buffer.from(reescrever(body.toString("utf8"), "html"));
      if (ext === ".css") body = Buffer.from(reescrever(body.toString("utf8"), "css"));
      res.writeHead(200, { "content-type": MIME[ext] || "application/octet-stream" });
      res.end(body);
    } catch (e) {
      res.writeHead(502, { "content-type": "text/plain" });
      res.end(String(e));
    }
  });
  await new Promise((ok) => srv.listen(porta, "127.0.0.1", ok));
  const url = `http://127.0.0.1:${srv.address().port}`;
  return { url, fechar: () => new Promise((ok) => srv.close(ok)) };
}
