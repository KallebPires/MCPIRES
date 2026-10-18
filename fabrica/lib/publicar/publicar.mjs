// @ts-check
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { join } from "node:path";
import { caminhos } from "../raiz.mjs";
import { lerCliente } from "../clientes.mjs";
import { urlPublica } from "../build.mjs";
import { registrar } from "../metricas.mjs";
import { erroDado, erroUso } from "../erros.mjs";
import { exigirCredenciais, gerarConfig, nomeWorker, rodarWrangler, exigirSucesso, urlWorkersDev, usaWorkersDev } from "./wrangler.mjs";
import { conferir, conferirFora } from "./conferir.mjs";

function hashDoBuild(slug) {
  const arq = join(caminhos().dist, slug, "index.html");
  if (!existsSync(arq)) throw erroUso(`dist/${slug}/index.html não existe; rode "fabrica build ${slug}" antes`);
  const hash = /<meta name="fabrica-build" content="([0-9a-f]+)">/.exec(readFileSync(arq, "utf8"))?.[1];
  if (!hash) throw erroDado(`dist/${slug}/index.html sem meta fabrica-build; rode o build de novo`);
  return hash;
}

/**
 * Publica dist/<slug>/ (SPEC §7.1). Produção só com cliente ativo, nada a
 * confirmar e relatório do avaliador aprovado para este mesmo hash.
 * @param {{ slug: string, preview?: boolean, wrangler?: typeof rodarWrangler, fetchFn?: typeof fetch, intervaloMs?: number }} o
 */
export async function publicar({ slug, preview = false, wrangler = rodarWrangler, fetchFn = fetch, intervaloMs = 6000 }) {
  const cliente = lerCliente(slug);
  const hash = hashDoBuild(slug);
  if (!preview) {
    if (cliente.status !== "ativo") throw erroDado(`${slug} está com status "${cliente.status}"; só "ativo" vai para produção (use --preview para prévia)`);
    if (cliente.confirmar.length) throw erroDado(`${slug} tem ${cliente.confirmar.length} dado(s) a confirmar com o cliente`, cliente.confirmar);
    const rel = join(caminhos().relatorios, slug, `${hash}.json`);
    const aprovado = existsSync(rel) && JSON.parse(readFileSync(rel, "utf8")).aprovado === true;
    if (!aprovado) throw erroDado(`não há avaliação aprovada para o build ${hash}; rode "fabrica avaliar ${slug}"`);
  }
  exigirCredenciais();
  const { dist } = caminhos();
  if (preview) writeFileSync(join(dist, slug, "_headers"), "/*\n  X-Robots-Tag: noindex\n");
  const config = gerarConfig(slug, { preview });
  const r = await wrangler(["deploy", "--config", config], { cwd: dist });
  exigirSucesso(r, "publicar");
  const url = preview || usaWorkersDev() ? urlWorkersDev(r.saida) : urlPublica(slug);
  if (!url) throw erroDado("o wrangler publicou mas não imprimiu a URL workers.dev; confira o subdomínio workers.dev da conta");
  const conferido = await conferir(url, hash, { fetchFn, intervaloMs });
  registrar(preview ? "preview" : "publicado", slug, { hash, url });
  return { slug, preview, worker: nomeWorker(slug, preview), url, hash, tentativas: conferido.tentativas };
}

/** Inversa de publicar: apaga o Worker e confirma que a URL parou de servir o build. */
export async function despublicar({ slug, url = null, preview = false, wrangler = rodarWrangler, fetchFn = fetch, intervaloMs = 6000 }) {
  lerCliente(slug);
  exigirCredenciais();
  const nome = nomeWorker(slug, preview);
  const alvo = url ?? (preview || usaWorkersDev() ? null : urlPublica(slug));
  const hash = existsSync(join(caminhos().dist, slug, "index.html")) ? hashDoBuild(slug) : null;
  const r = await wrangler(["delete", nome]);
  exigirSucesso(r, "despublicar");
  const conferido = alvo && hash ? await conferirFora(alvo, hash, { fetchFn, intervaloMs }) : null;
  registrar("despublicado", slug, { worker: nome });
  return { slug, worker: nome, url: alvo, conferido: Boolean(conferido) };
}
