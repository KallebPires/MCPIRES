// @ts-check
// JSON do cliente + molde -> dist/<slug>/ (SPEC §5). Regras que este arquivo garante:
// nunca chama rede, nunca renderiza dado inválido, nunca deixa build pela metade,
// e o mesmo JSON + mesmo molde geram os mesmos bytes.
import { writeFileSync, mkdirSync, rmSync, renameSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";
import { Liquid } from "liquidjs";
import { caminhos } from "./raiz.mjs";
import { lerCliente } from "./clientes.mjs";
import { fotos } from "./schema/cliente.mjs";
import { FONTES } from "./schema/fontes.mjs";
import { hashBuild } from "./hash.mjs";
import { registrar } from "./metricas.mjs";
import { erroDado } from "./erros.mjs";

const VERSAO_LIQUID = createRequire(import.meta.url)("liquidjs/package.json").version;
const ARQUIVOS_MOTOR = [fileURLToPath(import.meta.url)];

export const dominio = () => process.env.FABRICA_DOMINIO || "genesisinnovation.io";
// Domínio próprio (padrão genesisinnovation.io): <slug>.<domínio>. Sem domínio
// (FABRICA_DOMINIO=<conta>.workers.dev): o endereço grátis do Worker fab-<slug>.
export const urlPublica = (slug) => dominio().endsWith(".workers.dev") ? `https://fab-${slug}.${dominio()}/` : `https://${slug}.${dominio()}/`;

/** R$ 1.234,56 sem depender do ICU do Node (o HTML tem de ser idêntico em qualquer máquina). */
export function brl(centavos) {
  const n = Number(centavos);
  if (!Number.isInteger(n) || n < 0) throw new Error(`valor em centavos inválido: ${centavos}`);
  const reais = String(Math.floor(n / 100)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `R$ ${reais},${String(n % 100).padStart(2, "0")}`;
}

// Com strictVariables, ler campo ausente é erro. Campos opcionais viram null/[]
// aqui, num lugar só, para o molde poder testar "{% if campo %}" com segurança.
function normalizar(c) {
  return {
    ...c,
    contato: { endereco: null, instagram: null, ...c.contato, horario: c.contato.horario ?? [] },
    servicos: c.servicos.map((s) => ({ preco: null, destaque: false, ...s })),
    depoimentos: c.depoimentos.map((d) => ({ papel: null, ...d })),
  };
}

function jsonLd(c, url) {
  const ld = {
    "@context": "https://schema.org",
    "@type": "LocalBusiness",
    name: c.marca.nome,
    description: c.marca.descricao,
    url,
    image: c.hero.foto.url,
    telephone: `+${c.contato.whatsapp}`,
    address: {
      "@type": "PostalAddress",
      ...(c.contato.endereco ? { streetAddress: c.contato.endereco } : {}),
      addressLocality: c.marca.cidade,
      addressRegion: c.marca.uf,
      addressCountry: "BR",
    },
  };
  // "<" escapado: um texto do cliente com "</script>" não pode fechar a tag.
  return JSON.stringify(ld).replace(/</g, "\\u003c");
}

function favicon(c) {
  const letra = (c.marca.nome.match(/[A-Za-zÀ-ÿ0-9]/)?.[0] ?? "•").toUpperCase();
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="${c.tema.cor_primaria}"/><text x="32" y="44" text-anchor="middle" font-family="system-ui,sans-serif" font-size="36" font-weight="700" fill="#fff">${letra}</text></svg>\n`;
}

/** @returns {Promise<{ slug: string, hash: string, pasta: string, url: string }>} */
export async function build(slug) {
  const cliente = lerCliente(slug);

  const pendentes = fotos(cliente).filter(([, f]) => !("url" in f)).map(([p]) => p.join("."));
  if (pendentes.length) {
    throw erroDado(`foto(s) ainda sem URL; rode "fabrica fotos ${slug}" antes do build`, pendentes);
  }

  const { moldes, dist } = caminhos();
  const pastaMolde = join(moldes, cliente.molde);
  const url = urlPublica(slug);
  const hash = hashBuild({ cliente, pastaMolde, arquivosMotor: ARQUIVOS_MOTOR, extras: { liquidjs: VERSAO_LIQUID, url } });

  // outputEscape: o liquidjs não escapa HTML por padrão; sem isto um "<script>" no
  // JSON do cliente entraria cru na página (pego pelo teste texto_do_cliente_e_escapado_no_html).
  const engine = new Liquid({ root: pastaMolde, extname: ".liquid", strictVariables: true, strictFilters: true, outputEscape: "escape" });
  engine.registerFilter("brl", brl);
  // encodeURIComponent em vez do url_encode do Liquid, que troca espaço por "+":
  // no link do WhatsApp o "+" pode chegar literal na mensagem do visitante.
  engine.registerFilter("uri", (v) => encodeURIComponent(String(v)));

  const creditos = [...new Set(fotos(cliente).map(([, f]) => f.credito))].join(", ");
  const dados = {
    ...normalizar(cliente),
    build: { hash, url, fonte_google: FONTES[cliente.tema.fonte], json_ld: jsonLd(cliente, url), creditos_fotos: creditos },
  };
  const html = await engine.renderFile("index", dados);

  const final = join(dist, slug);
  const tmp = `${final}.tmp`;
  rmSync(tmp, { recursive: true, force: true });
  mkdirSync(tmp, { recursive: true });
  writeFileSync(join(tmp, "index.html"), html);
  writeFileSync(join(tmp, "favicon.svg"), favicon(cliente));
  rmSync(final, { recursive: true, force: true });
  renameSync(tmp, final);

  registrar("build", slug, { hash });
  return { slug, hash, pasta: final, url };
}

