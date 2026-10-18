// @ts-check
import { readFileSync, writeFileSync } from "node:fs";
import { arquivoCliente, lerCliente } from "../clientes.mjs";
import { fotos } from "../schema/cliente.mjs";
import { buscarFoto } from "../imagens.mjs";
import { erroDado, erroUso } from "../erros.mjs";

export const descricao = "troca cada foto {busca} do cliente por uma foto real (Pexels/Unsplash)";
export const uso = "fotos <slug>";

export async function executar(args, { fetchFn } = {}) {
  const slug = args.find((a) => !a.startsWith("--"));
  if (!slug) throw erroUso("informe o slug do cliente");
  const cliente = lerCliente(slug);
  const pendentes = fotos(cliente).filter(([, f]) => "busca" in f);
  if (!pendentes.length) return { trocadas: [], texto: "nenhuma foto por buscar" };
  // Edita o JSON cru (não o objeto validado com defaults) para não reescrever o resto do arquivo.
  const arq = arquivoCliente(slug);
  const cru = JSON.parse(readFileSync(arq, "utf8"));
  const semFoto = [];
  const trocadas = [];
  for (const [caminho, f] of pendentes) {
    const achada = await buscarFoto(f.busca, { fetchFn });
    if (!achada) { semFoto.push(`${caminho.join(".")}: nada para "${f.busca}"`); continue; }
    let alvo = cru;
    for (const p of caminho.slice(0, -1)) alvo = alvo[p];
    alvo[caminho.at(-1)] = achada;
    trocadas.push(caminho.join("."));
  }
  writeFileSync(arq, JSON.stringify(cru, null, 2) + "\n");
  if (semFoto.length) throw erroDado("nenhuma foto encontrada para algumas buscas; troque os termos", semFoto);
  return { trocadas, texto: trocadas.map((t) => `ok: ${t}`).join("\n") };
}
