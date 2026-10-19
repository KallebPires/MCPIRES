// @ts-check
// Regras do formulário público de pedido (SPEC §7.3), sem rede: validar o que o
// visitante mandou e montar o corpo da issue. O corpo sai no MESMO formato do
// template .github/ISSUE_TEMPLATE/pedido-site.yml ("### Rótulo\n\nvalor"), para
// a esteira pedido-site.yml e o lerBriefing lerem sem caso especial.
import { slugificar } from "../../lib/briefing.mjs";

export const UFS = Object.freeze(["AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG",
  "PA", "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO"]);

/** Campo do formulário -> [rótulo do template, obrigatório, tamanho máximo]. A ordem é a da issue. */
export const CAMPOS = Object.freeze({
  nome: ["Nome do negócio", true, 80],
  ramo: ["Ramo", true, 60],
  cidade: ["Cidade", true, 60],
  uf: ["UF", true, 2],
  whatsapp: ["WhatsApp", true, 20],
  servicos: ["Serviços e preços", true, 2000],
  diferenciais: ["Diferenciais", false, 1000],
  endereco: ["Endereço", false, 200],
  instagram: ["Instagram", false, 30],
  horario: ["Horário", false, 300],
  referencias: ["Sites de referência", false, 600],
  observacoes: ["Observações", false, 1000],
});

/**
 * Texto livre vindo de estranho. Tira caractere de controle e o "#" do começo de
 * linha: um valor com "\n### WhatsApp\n\n..." criaria um campo novo no corpo
 * da issue e trocaria o número do cliente na leitura do briefing.
 * @param {unknown} v
 */
export function limpar(v) {
  return String(v ?? "")
    .replace(/\r\n?/g, "\n")
    .replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, "")
    .replace(/^[ \t]*#+[ \t]*/gm, "")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

/** "(47) 99999-0000" -> "5547999990000"; null se não parece celular/fixo brasileiro. */
export function normalizarWhatsapp(v) {
  const bruto = String(v ?? "").trim();
  // "+1 415 555 0100" tem 11 dígitos e passaria por DDD 14: só o "+" diz que é estrangeiro
  if (bruto.startsWith("+") && !/^\+\s*55/.test(bruto)) return null;
  const d = bruto.replace(/\D/g, "");
  if (d.length === 10 || d.length === 11) return "55" + d;
  if ((d.length === 12 || d.length === 13) && d.startsWith("55")) return d;
  return null;
}

const EMAIL = /^[^\s@]{1,64}@[^\s@]{1,190}\.[a-z]{2,}$/i;
const INSTAGRAM = /^[a-z0-9._]{1,30}$/i;

/**
 * @param {Record<string, unknown>} entrada campos do formulário (já como objeto)
 * @returns {{ ok: true, pedido: { slug: string, campos: Record<string,string>, email: string } }
 *         | { ok: false, erros: string[] }}
 * As mensagens citam o campo e o motivo, nunca o valor (ele volta para a tela).
 */
export function validarPedido(entrada) {
  const erros = [];
  const campos = /** @type {Record<string,string>} */ ({});
  for (const [chave, [rotulo, obrigatorio, max]] of Object.entries(CAMPOS)) {
    const valor = limpar(entrada[chave]);
    if (!valor) { if (obrigatorio) erros.push(`${rotulo}: obrigatório`); continue; }
    if (valor.length > max) { erros.push(`${rotulo}: no máximo ${max} caracteres`); continue; }
    campos[chave] = valor;
  }
  if (campos.uf) {
    campos.uf = campos.uf.toUpperCase();
    if (!UFS.includes(campos.uf)) erros.push("UF: sigla inválida");
  }
  if (campos.whatsapp) {
    const n = normalizarWhatsapp(campos.whatsapp);
    if (!n) erros.push("WhatsApp: use DDD + número, ex.: (47) 99999-0000");
    else campos.whatsapp = n;
  }
  if (campos.instagram) {
    campos.instagram = campos.instagram.replace(/^@/, "");
    if (!INSTAGRAM.test(campos.instagram)) erros.push("Instagram: só o usuário, sem espaço");
  }
  if (campos.referencias) {
    const links = campos.referencias.split(/\s+/).filter(Boolean);
    if (links.length > 3) erros.push("Sites de referência: no máximo 3");
    else if (!links.every((l) => { try { return /^https?:$/.test(new URL(l).protocol); } catch { return false; } })) {
      erros.push("Sites de referência: links completos, começando com https://");
    } else campos.referencias = links.join("\n");
  }
  const email = limpar(entrada.email);
  if (!EMAIL.test(email) || email.length > 254) erros.push("E-mail: inválido");
  const aceite = entrada.lgpd;
  if (!(aceite === true || aceite === "on" || aceite === "sim")) erros.push("LGPD: é preciso aceitar o uso dos dados para o orçamento");
  const slug = campos.nome ? slugificar(campos.nome) : "";
  if (campos.nome && slug.length < 3) erros.push("Nome do negócio: precisa de pelo menos 3 letras ou números");
  if (erros.length) return { ok: false, erros };
  return { ok: true, pedido: { slug, campos, email } };
}

/** Corpo da issue, no formato do template. O e-mail vai num campo que o lerBriefing ignora: dado de contato, não do site. */
export function corpoIssue({ campos, email }) {
  const blocos = Object.entries(CAMPOS).map(([chave, [rotulo]]) => `### ${rotulo}\n\n${campos[chave] ?? "_No response_"}`);
  blocos.push(`### Contato (e-mail)\n\n${email}`);
  blocos.push("### Origem\n\nFormulário público (Turnstile conferido). Confirme os dados com o cliente antes de publicar.");
  return blocos.join("\n\n") + "\n";
}
