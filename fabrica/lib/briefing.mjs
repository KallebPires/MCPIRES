// @ts-check
// Lê o corpo de uma issue criada pelo formulário de pedido de site
// (.github/ISSUE_TEMPLATE/pedido-site.yml). O GitHub grava cada campo como
// "### Rótulo\n\nvalor". O slug sai daqui, por regra, e não do modelo de IA:
// o mesmo pedido tem de dar sempre o mesmo nome de arquivo.

const CAMPOS = Object.freeze({
  "Nome do negócio": "nome",
  "Ramo": "ramo",
  "Cidade": "cidade",
  "UF": "uf",
  "WhatsApp": "whatsapp",
  "Serviços e preços": "servicos",
  "Diferenciais": "diferenciais",
  "Endereço": "endereco",
  "Instagram": "instagram",
  "Horário": "horario",
  "Sites de referência": "referencias",
  "Observações": "observacoes",
});

const SEM_RESPOSTA = new Set(["_No response_", "_Sem resposta_", ""]);

export function slugificar(texto) {
  return String(texto)
    .normalize("NFD").replace(/[̀-ͯ]/g, "")
    .toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "")
    .slice(0, 40).replace(/-+$/g, "");
}

/** @param {string} corpo corpo da issue @returns {{ slug: string, campos: Record<string, string>, faltando: string[] }} */
export function lerBriefing(corpo) {
  const campos = /** @type {Record<string, string>} */ ({});
  const partes = String(corpo).replace(/\r\n/g, "\n").split(/^### /m).slice(1);
  for (const parte of partes) {
    const [rotulo, ...resto] = parte.split("\n");
    const chave = CAMPOS[rotulo.trim()];
    if (!chave) continue;
    const valor = resto.join("\n").trim();
    if (!SEM_RESPOSTA.has(valor)) campos[chave] = valor;
  }
  const obrigatorios = ["nome", "ramo", "cidade", "uf", "whatsapp", "servicos"];
  const faltando = obrigatorios.filter((k) => !campos[k]);
  const slug = campos.nome ? slugificar(campos.nome) : "";
  return { slug: slug.length >= 3 ? slug : "", campos, faltando };
}

/**
 * Corpo de uma issue de ajuste (.github/ISSUE_TEMPLATE/ajuste.yml): qual cliente
 * e o que mudar. O slug é conferido contra clientes/ por quem chama.
 * @param {string} corpo @returns {{ slug: string, pedido: string }}
 */
export function lerAjuste(corpo) {
  const campos = /** @type {Record<string, string>} */ ({});
  for (const parte of String(corpo).replace(/\r\n/g, "\n").split(/^### /m).slice(1)) {
    const [rotulo, ...resto] = parte.split("\n");
    const valor = resto.join("\n").trim();
    if (!SEM_RESPOSTA.has(valor)) campos[rotulo.trim()] = valor;
  }
  return { slug: (campos["Cliente (slug)"] || "").trim().toLowerCase(), pedido: campos["O que mudar"] || "" };
}
