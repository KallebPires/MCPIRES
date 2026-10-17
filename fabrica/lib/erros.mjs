// @ts-check
// Códigos de saída da CLI (SPEC §5). Um código por tipo de causa, para que um
// workflow ou agente saiba se adianta tentar de novo (4), se precisa de alguém
// configurar o ambiente (3) ou se o defeito está no JSON do cliente (1).
export const CODIGOS = Object.freeze({ ok: 0, dado: 1, uso: 2, ambiente: 3, externo: 4 });

export class ErroFabrica extends Error {
  /** @param {keyof typeof CODIGOS} tipo @param {string} mensagem @param {string[]} [detalhes] */
  constructor(tipo, mensagem, detalhes = []) {
    super(mensagem);
    this.tipo = tipo;
    this.codigo = CODIGOS[tipo];
    this.detalhes = detalhes;
  }
}

/** @param {string} m @param {string[]} [d] */ export const erroDado = (m, d) => new ErroFabrica("dado", m, d);
/** @param {string} m @param {string[]} [d] */ export const erroUso = (m, d) => new ErroFabrica("uso", m, d);
/** @param {string} m @param {string[]} [d] */ export const erroAmbiente = (m, d) => new ErroFabrica("ambiente", m, d);
/** @param {string} m @param {string[]} [d] */ export const erroExterno = (m, d) => new ErroFabrica("externo", m, d);
