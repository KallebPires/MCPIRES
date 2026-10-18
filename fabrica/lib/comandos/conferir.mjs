// @ts-check
import { readFileSync, existsSync } from "node:fs";
import { join } from "node:path";
import { caminhos } from "../raiz.mjs";
import { lerCliente } from "../clientes.mjs";
import { urlPublica } from "../build.mjs";
import { conferir } from "../publicar/conferir.mjs";
import { erroUso } from "../erros.mjs";

export const descricao = "confere que a URL do cliente responde 200 com o hash do build local";
export const uso = "conferir <slug> [--url URL] [--tentativas N]";

export async function executar(args) {
  const val = (n) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : null; };
  const url = val("--url");
  const tent = val("--tentativas");
  const slug = args.find((a) => !a.startsWith("--") && a !== url && a !== tent);
  if (!slug) throw erroUso("informe o slug do cliente");
  lerCliente(slug);
  const arq = join(caminhos().dist, slug, "index.html");
  const hash = existsSync(arq) ? /<meta name="fabrica-build" content="([0-9a-f]+)">/.exec(readFileSync(arq, "utf8"))?.[1] ?? null : null;
  const r = await conferir(url ?? urlPublica(slug), hash, { tentativas: tent ? Number(tent) : 3, intervaloMs: 3000 });
  return { ...r, texto: `ok: ${r.url} status ${r.status} hash ${r.hash}` };
}
