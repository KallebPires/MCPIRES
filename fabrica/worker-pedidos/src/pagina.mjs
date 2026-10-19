// @ts-check
// Páginas do formulário. Em .mjs (e não .html solto) porque a chave pública do
// Turnstile entra na página e o mesmo código roda no Worker e no teste em Node.
import { CAMPOS, UFS } from "./pedido.mjs";

/** @param {unknown} s */
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

const CSS = `:root{--tinta:#1d2430;--suave:#5b6472;--fundo:#f6f7f9;--cartao:#fff;--borda:#d6dae1;--cor:#0b5cad;--erro:#a3161c}
@media (prefers-color-scheme:dark){:root{--tinta:#e8ebf0;--suave:#a9b1bd;--fundo:#12161c;--cartao:#1b2129;--borda:#323a46;--cor:#6aa8ec;--erro:#ff8a8f}}
*{box-sizing:border-box}body{margin:0;background:var(--fundo);color:var(--tinta);font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:640px;margin:0 auto;padding:24px 16px 48px}h1{font-size:1.6rem;margin:.2em 0}p.sub{color:var(--suave);margin-top:0}
form,.cartao{background:var(--cartao);border:1px solid var(--borda);border-radius:12px;padding:20px}
label{display:block;font-weight:600;margin:16px 0 4px}label small{font-weight:400;color:var(--suave)}
input,select,textarea{width:100%;font:inherit;color:inherit;background:transparent;border:1px solid var(--borda);border-radius:8px;padding:10px}
textarea{min-height:90px;resize:vertical}.linha{display:grid;grid-template-columns:1fr 96px;gap:12px}
.aceite{display:flex;gap:8px;align-items:flex-start;font-weight:400}.aceite input{width:auto;margin-top:5px}
button{margin-top:20px;width:100%;font:inherit;font-weight:700;color:#fff;background:var(--cor);border:0;border-radius:8px;padding:14px;cursor:pointer}
@media (prefers-color-scheme:dark){button{color:#0d1726}}
.erros{border-color:var(--erro);color:var(--erro)}.mel{position:absolute;left:-9999px}`;

function casca(titulo, corpo) {
  return `<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${esc(titulo)}</title><meta name="robots" content="noindex"><style>${CSS}</style></head><body><main>${corpo}</main></body></html>`;
}

const campo = (nome, extra = "") => {
  const [rotulo, obrigatorio, max] = CAMPOS[nome];
  return { rotulo: esc(rotulo), attrs: `id="${nome}" name="${nome}" maxlength="${max}"${obrigatorio ? " required" : ""}${extra}` };
};

/** @param {{ siteKey: string }} o */
export function paginaFormulario({ siteKey }) {
  const t = (nome, dica = "", extra = "") => { const c = campo(nome, extra); return `<label for="${nome}">${c.rotulo}${dica ? ` <small>${esc(dica)}</small>` : ""}</label><input ${c.attrs}>`; };
  const a = (nome, dica = "") => { const c = campo(nome); return `<label for="${nome}">${c.rotulo}${dica ? ` <small>${esc(dica)}</small>` : ""}</label><textarea ${c.attrs}></textarea>`; };
  const uf = campo("uf");
  return casca("Pedir um site", `<h1>Peça o site do seu negócio</h1>
<p class="sub">Preencha com os dados reais. A gente monta o site, confere com você pelo WhatsApp e só publica com o seu ok.</p>
<form method="post" action="/pedido">
${t("nome", "", ' autocomplete="organization"')}
${t("ramo", "ex.: fisioterapia, barbearia, contabilidade")}
<div class="linha"><div>${t("cidade", "", ' autocomplete="address-level2"')}</div>
<div><label for="uf">${uf.rotulo}</label><select id="uf" name="uf" required><option value=""></option>${UFS.map((u) => `<option>${u}</option>`).join("")}</select></div></div>
${t("whatsapp", "com DDD", ' inputmode="tel" autocomplete="tel" placeholder="(47) 99999-0000"')}
${a("servicos", "um por linha; preço só se quiser mostrar")}
${a("diferenciais")}
${t("endereco", "opcional", ' autocomplete="street-address"')}
${t("instagram", "só o usuário, sem @")}
${a("horario", "ex.: segunda a sexta, 8h às 18h")}
${a("referencias", "até 3 links de sites que você gosta")}
${a("observacoes")}
<label for="email">E-mail para contato</label><input id="email" name="email" type="email" maxlength="254" required autocomplete="email">
<input class="mel" name="site" tabindex="-1" autocomplete="off" aria-hidden="true">
<label class="aceite"><input type="checkbox" name="lgpd" value="sim" required> Autorizo o uso destes dados para montar o orçamento e o site, conforme a LGPD.</label>
<div class="cf-turnstile" data-sitekey="${esc(siteKey)}" data-language="pt-br" style="margin-top:16px"></div>
<button type="submit">Enviar pedido</button>
</form>
<script src="https://challenges.cloudflare.com/turnstile/v0/api.js" async defer></script>`);
}

/** @param {{ numero: number }} o */
export function paginaRecebido({ numero }) {
  return casca("Pedido recebido", `<div class="cartao"><h1>Pedido nº ${esc(numero)} recebido</h1>
<p>Obrigado! Vamos montar o seu site e chamar você no WhatsApp para conferir os dados antes de publicar.</p></div>`);
}

/** @param {{ erros: string[] }} o */
export function paginaErro({ erros }) {
  return casca("Revise o pedido", `<div class="cartao erros"><h1>Faltou ajustar</h1><ul>${erros.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>
<p><a href="/">Voltar ao formulário</a> (use o botão voltar do navegador para não perder o que digitou).</p></div>`);
}
