// @ts-check
// Relatório mensal do cliente (SPEC §7.5). Recebe números já medidos (checks
// do monitor, ajustes mergeados, incidentes) e só formata: quem mede são os
// workflows, aqui não se estima nada.
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { Liquid } from "liquidjs";
import { caminhos } from "./raiz.mjs";
import { lerCliente } from "./clientes.mjs";
import { urlPublica } from "./build.mjs";
import { erroUso } from "./erros.mjs";

/** "2026-09-05" vira "05/09": o relatório vai para o cliente, não para o sistema. */
export const dataBR = (iso) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;

const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];

export function nomeMes(mes) {
  const m = /^(\d{4})-(\d{2})$/.exec(mes);
  if (!m || Number(m[2]) < 1 || Number(m[2]) > 12) throw erroUso("mês no formato AAAA-MM (ex.: 2026-10)");
  return `${MESES[Number(m[2]) - 1]} de ${m[1]}`;
}

/** Limites do mês em milissegundos UTC: [início, fim). */
export function limitesDoMes(mes) {
  nomeMes(mes);
  const [a, m] = mes.split("-").map(Number);
  return [Date.UTC(a, m - 1, 1), Date.UTC(a, m, 1)];
}

/**
 * Disponibilidade do mês a partir das issues "fora-do-ar" (abertura = queda
 * detectada, fechamento = volta detectada). Sem banco: o histórico é o GitHub.
 * Arredonda para baixo; mês ainda não começado ou sem monitor = "sem dados".
 * @param {string} mes @param {{abertura: string, fechamento?: string|null}[]} incidentes @param {number} [agora]
 */
export function disponibilidade(mes, incidentes, agora = Date.now(), monitorAtivoDesde = null) {
  const [ini, fimMes] = limitesDoMes(mes);
  const inicio = monitorAtivoDesde ? Math.max(ini, Date.parse(monitorAtivoDesde)) : ini;
  const fim = Math.min(fimMes, agora);
  if (fim <= inicio) return "sem dados";
  let fora = 0;
  for (const i of incidentes) {
    const a = Math.max(Date.parse(i.abertura), inicio);
    const f = Math.min(i.fechamento ? Date.parse(i.fechamento) : fim, fim);
    if (f > a) fora += f - a;
  }
  const pct = Math.floor((1 - fora / (fim - inicio)) * 1000) / 10;
  return `${pct.toFixed(1).replace(".", ",")}%`;
}

/**
 * @param {{ slug: string, mes: string, nota?: number|null, agora?: number, monitorAtivoDesde?: string|null,
 *           ajustes?: {data: string, titulo: string}[],
 *           incidentes?: {abertura: string, fechamento?: string|null, titulo: string}[] }} d
 */
export async function gerarRelatorio(d) {
  const c = lerCliente(d.slug);
  const engine = new Liquid({ root: join(caminhos().moldes, "_relatorio"), extname: ".liquid", strictVariables: true, outputEscape: "escape" });
  const html = await engine.renderFile("mensal", {
    marca: c.marca, tema: c.tema, url: urlPublica(d.slug), mes_nome: nomeMes(d.mes),
    disponibilidade: disponibilidade(d.mes, d.incidentes ?? [], d.agora ?? Date.now(), d.monitorAtivoDesde ?? null),
    nota: d.nota ?? "—", ajustes: (d.ajustes ?? []).map((a) => ({ ...a, data: dataBR(a.data) })),
    incidentes: (d.incidentes ?? []).map((i) => ({ data: dataBR(i.abertura), titulo: i.titulo })),
  });
  const pasta = join(caminhos().relatorios, d.slug);
  mkdirSync(pasta, { recursive: true });
  const arq = join(pasta, `mensal-${d.mes}.html`);
  writeFileSync(arq, html);
  return { arquivo: arq, html };
}
