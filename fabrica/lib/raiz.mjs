// @ts-check
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

// FABRICA_RAIZ existe para os testes rodarem numa pasta temporária sem tocar
// nos clientes reais; em uso normal a raiz é a pasta do pacote.
export const RAIZ_PACOTE = join(dirname(fileURLToPath(import.meta.url)), "..");
export const raiz = () => process.env.FABRICA_RAIZ || RAIZ_PACOTE;
export const caminhos = () => {
  const r = raiz();
  return {
    raiz: r,
    clientes: join(r, "clientes"),
    moldes: join(RAIZ_PACOTE, "moldes"),
    dist: join(r, "dist"),
    relatorios: join(r, "relatorios"),
    publicados: join(r, "publicados"),
    metricas: join(r, "metricas"),
  };
};
