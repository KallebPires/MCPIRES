// @ts-check
import { rmSync, existsSync } from "node:fs";
import { join } from "node:path";
import { caminhos } from "../raiz.mjs";
import { arquivoCliente, lerCliente } from "../clientes.mjs";
import { erroUso } from "../erros.mjs";

export const descricao = "inversa de novo: apaga um cliente que nunca foi publicado";
export const uso = "remover <slug>";

export async function executar(args) {
  const slug = args.find((a) => !a.startsWith("--"));
  if (!slug) throw erroUso("informe o slug do cliente");
  const arq = arquivoCliente(slug);
  if (!existsSync(arq)) throw erroUso(`clientes/${slug}.json não existe`);
  const { relatorios, dist } = caminhos();
  // Cliente ativo está no ar: apagar o JSON deixaria um site publicado sem a
  // fonte que o reconstrói. Primeiro "pausado" (o deploy tira do ar), depois remover.
  let status = null;
  try { status = lerCliente(slug).status; } catch { /* JSON inválido não está no ar */ }
  if (status === "ativo") throw erroUso(`${slug} está ativo (no ar); mude o status para "pausado", publique a mudança e só então remova`);
  rmSync(arq);
  rmSync(join(relatorios, slug), { recursive: true, force: true });
  rmSync(join(dist, slug), { recursive: true, force: true });
  return { removido: slug, texto: `ok: ${slug} removido (JSON, relatórios e dist)` };
}
