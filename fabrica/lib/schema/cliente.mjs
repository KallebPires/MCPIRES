// @ts-check
// Contrato do JSON do cliente (SPEC §3). O build só renderiza o que passa
// aqui: este arquivo é o que impede um dado ruim de virar um site ruim.
import { z } from "zod";
import { contraste } from "./contraste.mjs";
import { NOMES_FONTES } from "./fontes.mjs";

export const UFS = /** @type {const} */ ([
  "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA",
  "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
]);
export const MOLDES = /** @type {const} */ (["servico-local"]);
export const ORIGENS_FOTO = ["https://images.pexels.com/", "https://images.unsplash.com/"];
export const CONTRASTE_MINIMO = 4.5;

const texto = (min, max) => z.string().trim().min(min).max(max);

// Foto resolvida ({url…}) ou ainda por buscar ({busca}). O build recusa a
// segunda forma: buscar foto é rede, e o build tem de ser determinístico.
const FotoResolvida = z.object({
  url: z.string().url().startsWith("https://"),
  alt: texto(5, 140),
  credito: texto(2, 80),
  licenca: texto(2, 200).optional(),
}).strict();
const FotoPorBuscar = z.object({ busca: texto(3, 120) }).strict();
const Foto = z.union([FotoResolvida, FotoPorBuscar]);

const Preco = z.union([
  z.literal("sob consulta"),
  z.object({
    valor_centavos: z.number().int().nonnegative(),
    periodo: z.enum(["mês", "aula", "sessão"]).optional(),
  }).strict(),
]);

export const ClienteSchema = z.object({
  versao: z.literal(1),
  slug: z.string().min(3).max(40).regex(/^[a-z0-9]+(-[a-z0-9]+)*$/, "use só letras minúsculas, números e hífen (ex.: studio-exemplo)"),
  molde: z.enum(MOLDES),
  status: z.enum(["rascunho", "ativo", "pausado"]),
  marca: z.object({
    nome: texto(2, 40),
    descricao: texto(50, 160),
    cidade: texto(2, 60),
    uf: z.enum(UFS),
  }).strict(),
  contato: z.object({
    whatsapp: z.string().regex(/^55\d{10,11}$/, "use DDI 55 + DDD + número, só dígitos (ex.: 5547999990000)"),
    mensagem_whatsapp: texto(10, 120),
    telefone_exibicao: texto(8, 20),
    endereco: texto(10, 120).optional(),
    instagram: z.string().regex(/^[A-Za-z0-9._]{1,30}$/, "use só o usuário, sem @ nem URL").optional(),
    horario: z.array(z.object({ dias: texto(3, 40), horas: texto(3, 40) }).strict()).max(7).optional(),
  }).strict(),
  tema: z.object({
    cor_primaria: z.string().regex(/^#[0-9a-fA-F]{6}$/, "use hex #rrggbb"),
    cor_primaria_escura: z.string().regex(/^#[0-9a-fA-F]{6}$/, "use hex #rrggbb"),
    fonte: z.enum(NOMES_FONTES),
  }).strict(),
  hero: z.object({
    titulo: texto(10, 60),
    subtitulo: texto(40, 200),
    foto: Foto,
    botao: texto(3, 30),
  }).strict(),
  sobre: z.object({ titulo: texto(5, 60), texto: texto(80, 500), foto: Foto }).strict(),
  servicos: z.array(z.object({
    nome: texto(3, 40),
    descricao: texto(20, 160),
    preco: Preco.optional(),
    destaque: z.boolean().optional(),
  }).strict()).min(2).max(9),
  diferenciais: z.object({
    foto: Foto,
    itens: z.array(z.object({ titulo: texto(3, 40), texto: texto(20, 160) }).strict()).min(3).max(6),
  }).strict(),
  depoimentos: z.array(z.object({ texto: texto(20, 280), nome: texto(2, 40), papel: texto(2, 40).optional() }).strict()).max(6).default([]),
  faq: z.array(z.object({ pergunta: texto(10, 120), resposta: texto(20, 500) }).strict()).max(10).default([]),
  confirmar: z.array(z.string().min(1).max(80)).default([]),
}).strict().superRefine((c, ctx) => {
  const destaques = c.servicos.filter((s) => s.destaque).length;
  if (destaques > 1) ctx.addIssue({ code: "custom", path: ["servicos"], message: `no máximo 1 serviço com destaque (há ${destaques})` });

  const r = contraste("#ffffff", c.tema.cor_primaria);
  if (r < CONTRASTE_MINIMO) {
    ctx.addIssue({ code: "custom", path: ["tema", "cor_primaria"], message: `texto branco sobre esta cor tem contraste ${r.toFixed(2)}:1; o mínimo é ${CONTRASTE_MINIMO}:1, escureça a cor` });
  }

  for (const [caminho, foto] of fotos(c)) {
    if ("url" in foto && !foto.licenca && !ORIGENS_FOTO.some((o) => foto.url.startsWith(o))) {
      ctx.addIssue({ code: "custom", path: [...caminho, "url"], message: `foto fora de ${ORIGENS_FOTO.join(" ou ")} precisa do campo "licenca"` });
    }
  }

  if (c.status === "ativo" && c.confirmar.length > 0) {
    ctx.addIssue({ code: "custom", path: ["confirmar"], message: `cliente ativo não pode ter dado a confirmar (${c.confirmar.length} pendente(s)); confirme com o cliente e esvazie a lista` });
  }
});

/** Todas as fotos do cliente, com o caminho de cada uma. */
export function fotos(c) {
  return /** @type {[ (string|number)[], any ][]} */ ([
    [["hero", "foto"], c.hero.foto],
    [["sobre", "foto"], c.sobre.foto],
    [["diferenciais", "foto"], c.diferenciais.foto],
  ]);
}

// Mensagem por issue sem repetir o valor recebido: o JSON tem dado pessoal do
// cliente (telefone, endereço), e erro vai parar em log de CI e em PR público.
function mensagem(issue) {
  switch (issue.code) {
    case "invalid_type": return issue.received === "undefined" ? "campo obrigatório ausente" : `tipo errado: esperado ${issue.expected}, veio ${issue.received}`;
    case "too_small": return issue.type === "array" ? `mínimo de ${issue.minimum} item(ns)` : `mínimo de ${issue.minimum} caractere(s)`;
    case "too_big": return issue.type === "array" ? `máximo de ${issue.maximum} item(ns)` : `máximo de ${issue.maximum} caractere(s)`;
    case "invalid_enum_value": return `valor fora da lista; use um de: ${issue.options.join(", ")}`;
    case "invalid_literal": return `deve ser exatamente ${JSON.stringify(issue.expected)}`;
    case "unrecognized_keys": return `chave(s) desconhecida(s): ${issue.keys.join(", ")}`;
    case "invalid_union": return "formato não reconhecido (veja o exemplo em moldes/servico-local/exemplo.json)";
    case "invalid_string":
      if (issue.validation === "url") return "URL inválida";
      if (typeof issue.validation === "object" && "startsWith" in issue.validation) return `deve começar com ${issue.validation.startsWith}`;
      return issue.message;
    default: return issue.message;
  }
}

/**
 * Valida um objeto de cliente.
 * @param {unknown} dados
 * @param {{ slugEsperado?: string }} [opcoes] slug derivado do nome do arquivo
 * @returns {{ ok: true, cliente: z.infer<typeof ClienteSchema>, erros: [] } | { ok: false, cliente: null, erros: string[] }}
 */
export function validar(dados, { slugEsperado } = {}) {
  const r = ClienteSchema.safeParse(dados);
  const erros = r.success ? [] : r.error.issues.map((i) => `${i.path.join(".") || "(raiz)"}: ${mensagem(i)}`);
  if (r.success && slugEsperado && r.data.slug !== slugEsperado) {
    erros.push(`slug: deve ser igual ao nome do arquivo (${slugEsperado})`);
  }
  return erros.length ? { ok: false, cliente: null, erros } : { ok: true, cliente: /** @type {any} */ (r).data, erros: [] };
}
