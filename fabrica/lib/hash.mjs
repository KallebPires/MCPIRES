// @ts-check
import { createHash } from "node:crypto";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";

/** JSON com chaves ordenadas e sem espaços: a mesma informação dá o mesmo texto. */
export function canonico(valor) {
  if (Array.isArray(valor)) return `[${valor.map(canonico).join(",")}]`;
  if (valor && typeof valor === "object") {
    return `{${Object.keys(valor).sort().map((k) => `${JSON.stringify(k)}:${canonico(valor[k])}`).join(",")}}`;
  }
  return JSON.stringify(valor);
}

function arquivosDe(pasta) {
  const out = [];
  for (const nome of readdirSync(pasta).sort()) {
    const c = join(pasta, nome);
    if (statSync(c).isDirectory()) out.push(...arquivosDe(c));
    else out.push(c);
  }
  return out;
}

/**
 * Hash das entradas do build (SPEC §5): cliente + todos os arquivos do molde +
 * o próprio motor + versão do liquidjs + parâmetros. Qualquer mudança em algo
 * que altera o HTML muda o hash, e o deploy usa o hash para provar o que está no ar.
 */
export function hashBuild({ cliente, pastaMolde, arquivosMotor, extras }) {
  const h = createHash("sha256");
  h.update("cliente\0" + canonico(cliente) + "\0");
  for (const arq of arquivosDe(pastaMolde)) {
    h.update(`molde:${relative(pastaMolde, arq)}\0`);
    h.update(readFileSync(arq));
    h.update("\0");
  }
  for (const arq of arquivosMotor) {
    h.update(`motor:${arq.split("/").slice(-2).join("/")}\0`);
    h.update(readFileSync(arq));
    h.update("\0");
  }
  h.update("extras\0" + canonico(extras));
  return h.digest("hex").slice(0, 16);
}
