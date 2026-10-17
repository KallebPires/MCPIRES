// Utilitários de teste: cada teste roda numa raiz temporária própria
// (FABRICA_RAIZ), para nunca tocar clientes reais nem se misturar com outro teste.
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

export const EXEMPLO = JSON.parse(readFileSync(fileURLToPath(new URL("../moldes/servico-local/exemplo.json", import.meta.url)), "utf8"));
export const copia = () => structuredClone(EXEMPLO);

export function raizTemporaria() {
  const r = mkdtempSync(join(tmpdir(), "fabrica-teste-"));
  mkdirSync(join(r, "clientes"), { recursive: true });
  process.env.FABRICA_RAIZ = r;
  process.env.FABRICA_SEM_METRICAS = "1";
  return r;
}

export function gravarCliente(raiz, cliente, nomeArquivo = cliente.slug) {
  writeFileSync(join(raiz, "clientes", `${nomeArquivo}.json`), JSON.stringify(cliente, null, 2));
}
