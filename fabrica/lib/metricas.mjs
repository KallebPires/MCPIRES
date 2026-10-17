// @ts-check
import { appendFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { caminhos } from "./raiz.mjs";

/**
 * Uma linha por evento em metricas/eventos.jsonl (SPEC §7.5). FABRICA_SEM_METRICAS=1
 * desliga: build local de teste não deve sujar o histórico de produção.
 */
export function registrar(evento, slug, dados = {}) {
  if (process.env.FABRICA_SEM_METRICAS === "1") return;
  const { metricas } = caminhos();
  mkdirSync(metricas, { recursive: true });
  const linha = { ts: new Date().toISOString(), evento, slug, dados };
  appendFileSync(join(metricas, "eventos.jsonl"), JSON.stringify(linha) + "\n");
}
