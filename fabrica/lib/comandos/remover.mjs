// @ts-check
import { rmSync, existsSync } from "node:fs";
import { join } from "node:path";
import { caminhos } from "../raiz.mjs";
import { arquivoCliente } from "../clientes.mjs";
import { erroUso } from "../erros.mjs";

export const descricao = "inversa de novo: apaga um cliente que nunca foi publicado";
export const uso = "remover <slug>";

export async function executar(args) {
  const slug = args.find((a) => !a.startsWith("--"));
  if (!slug) throw erroUso("informe o slug do cliente");
  const arq = arquivoCliente(slug);
  if (!existsSync(arq)) throw erroUso(`clientes/${slug}.json não existe`);
  const { publicados, relatorios, dist } = caminhos();
  // Cliente publicado sai do ar com "despublicar"; apagar o JSON deixaria um
  // site no ar sem a fonte que o reconstrói.
  if (existsSync(join(publicados, `${slug}.json`))) throw erroUso(`${slug} está publicado; rode "fabrica despublicar ${slug}" antes`);
  rmSync(arq);
  rmSync(join(relatorios, slug), { recursive: true, force: true });
  rmSync(join(dist, slug), { recursive: true, force: true });
  return { removido: slug, texto: `ok: ${slug} removido (JSON, relatórios e dist)` };
}
