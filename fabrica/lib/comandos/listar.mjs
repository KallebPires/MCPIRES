// @ts-check
import { readFileSync } from "node:fs";
import { arquivoCliente, listarSlugs } from "../clientes.mjs";
import { erroUso } from "../erros.mjs";

export const descricao = "lista os clientes, opcionalmente por status (ativo, rascunho, pausado)";
export const uso = "listar [--status ativo]";

export async function executar(args) {
  const i = args.indexOf("--status");
  const status = i >= 0 ? args[i + 1] : null;
  if (status && !["ativo", "rascunho", "pausado"].includes(status)) throw erroUso("status deve ser ativo, rascunho ou pausado");
  // Lê só o campo status (sem validar o schema inteiro): o monitor não pode
  // parar de vigiar os outros sites porque um JSON está quebrado.
  const clientes = listarSlugs().map((slug) => {
    try { return { slug, status: JSON.parse(readFileSync(arquivoCliente(slug), "utf8")).status ?? "?" }; }
    catch { return { slug, status: "invalido" }; }
  });
  const filtrados = status ? clientes.filter((c) => c.status === status) : clientes;
  return { clientes: filtrados, texto: filtrados.map((c) => c.slug).join(" ") };
}
