// @ts-check
// Publicação na Cloudflare (SPEC §7.1): um Worker só de arquivos estáticos por
// cliente, sem código, sem servidor para cuidar. Requisição de arquivo estático
// não é cobrada, nem no plano grátis (developers.cloudflare.com/workers/platform/pricing).
import { spawn } from "node:child_process";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { caminhos } from "../raiz.mjs";
import { dominio } from "../build.mjs";
import { erroAmbiente, erroExterno } from "../erros.mjs";

export const DATA_COMPATIBILIDADE = "2026-10-01";
export const nomeWorker = (slug, preview = false) => `${preview ? "fabp" : "fab"}-${slug}`;

/** Domínio *.workers.dev não leva rota: o endereço é o do próprio Worker. */
export const usaWorkersDev = () => dominio().endsWith(".workers.dev");

export function exigirCredenciais(env = process.env) {
  const faltam = ["CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"].filter((k) => !env[k]);
  if (faltam.length) {
    throw erroAmbiente("credenciais da Cloudflare ausentes", faltam.map((k) => `defina ${k} (token: Workers Scripts Edit + Workers Routes Edit)`));
  }
}

/** Escreve dist/<slug>.wrangler.jsonc e devolve o caminho. */
export function gerarConfig(slug, { preview = false } = {}) {
  const { dist } = caminhos();
  const config = {
    name: nomeWorker(slug, preview),
    compatibility_date: DATA_COMPATIBILIDADE,
    assets: { directory: `./${slug}`, not_found_handling: "404-page" },
    // Preview e workers.dev não têm domínio próprio; produção com domínio ganha rota.
    ...(preview || usaWorkersDev() ? { workers_dev: true } : { routes: [{ pattern: `${slug}.${dominio()}`, custom_domain: true }] }),
  };
  const arq = join(dist, `${slug}${preview ? ".preview" : ""}.wrangler.jsonc`);
  writeFileSync(arq, JSON.stringify(config, null, 2) + "\n");
  return arq;
}

/**
 * Roda o wrangler e devolve { codigo, saida }. O token vai por variável de
 * ambiente e nunca aparece na saída que devolvemos.
 */
export function rodarWrangler(args, { cwd } = {}) {
  return new Promise((ok, falha) => {
    const p = spawn("npx", ["--no-install", "wrangler", ...args], { cwd, env: { ...process.env, CI: "1", WRANGLER_SEND_METRICS: "false" } });
    let saida = "";
    p.stdout.on("data", (d) => { saida += d; });
    p.stderr.on("data", (d) => { saida += d; });
    p.on("error", (e) => falha(erroAmbiente("não consegui rodar o wrangler", [String(e)])));
    p.on("close", (codigo) => ok({ codigo: codigo ?? 1, saida }));
  });
}

/** URL https://…workers.dev que o wrangler imprime ao publicar. */
export function urlWorkersDev(saida) {
  return /https:\/\/[a-z0-9.-]+\.workers\.dev/i.exec(saida)?.[0] ?? null;
}

export function exigirSucesso({ codigo, saida }, acao) {
  if (codigo !== 0) throw erroExterno(`wrangler falhou ao ${acao}`, saida.trim().split("\n").slice(-8));
}
