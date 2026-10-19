var __defProp = Object.defineProperty;
var __name = (target, value) => __defProp(target, "name", { value, configurable: true });

// ../lib/briefing.mjs
var CAMPOS = Object.freeze({
  "Nome do neg\xF3cio": "nome",
  "Ramo": "ramo",
  "Cidade": "cidade",
  "UF": "uf",
  "WhatsApp": "whatsapp",
  "Servi\xE7os e pre\xE7os": "servicos",
  "Diferenciais": "diferenciais",
  "Endere\xE7o": "endereco",
  "Instagram": "instagram",
  "Hor\xE1rio": "horario",
  "Sites de refer\xEAncia": "referencias",
  "Observa\xE7\xF5es": "observacoes"
});
function slugificar(texto) {
  return String(texto).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40).replace(/-+$/g, "");
}
__name(slugificar, "slugificar");

// src/pedido.mjs
var UFS = Object.freeze([
  "AC",
  "AL",
  "AP",
  "AM",
  "BA",
  "CE",
  "DF",
  "ES",
  "GO",
  "MA",
  "MT",
  "MS",
  "MG",
  "PA",
  "PB",
  "PR",
  "PE",
  "PI",
  "RJ",
  "RN",
  "RS",
  "RO",
  "RR",
  "SC",
  "SP",
  "SE",
  "TO"
]);
var CAMPOS2 = Object.freeze({
  nome: ["Nome do neg\xF3cio", true, 80],
  ramo: ["Ramo", true, 60],
  cidade: ["Cidade", true, 60],
  uf: ["UF", true, 2],
  whatsapp: ["WhatsApp", true, 20],
  servicos: ["Servi\xE7os e pre\xE7os", true, 2e3],
  diferenciais: ["Diferenciais", false, 1e3],
  endereco: ["Endere\xE7o", false, 200],
  instagram: ["Instagram", false, 30],
  horario: ["Hor\xE1rio", false, 300],
  referencias: ["Sites de refer\xEAncia", false, 600],
  observacoes: ["Observa\xE7\xF5es", false, 1e3]
});
function limpar(v) {
  return String(v ?? "").replace(/\r\n?/g, "\n").replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, "").replace(/^[ \t]*#+[ \t]*/gm, "").replace(/\n{3,}/g, "\n\n").trim();
}
__name(limpar, "limpar");
function normalizarWhatsapp(v) {
  const bruto = String(v ?? "").trim();
  if (bruto.startsWith("+") && !/^\+\s*55/.test(bruto)) return null;
  const d = bruto.replace(/\D/g, "");
  if (d.length === 10 || d.length === 11) return "55" + d;
  if ((d.length === 12 || d.length === 13) && d.startsWith("55")) return d;
  return null;
}
__name(normalizarWhatsapp, "normalizarWhatsapp");
var EMAIL = /^[^\s@]{1,64}@[^\s@]{1,190}\.[a-z]{2,}$/i;
var INSTAGRAM = /^[a-z0-9._]{1,30}$/i;
function validarPedido(entrada) {
  const erros = [];
  const campos = (
    /** @type {Record<string,string>} */
    {}
  );
  for (const [chave, [rotulo, obrigatorio, max]] of Object.entries(CAMPOS2)) {
    const valor = limpar(entrada[chave]);
    if (!valor) {
      if (obrigatorio) erros.push(`${rotulo}: obrigat\xF3rio`);
      continue;
    }
    if (valor.length > max) {
      erros.push(`${rotulo}: no m\xE1ximo ${max} caracteres`);
      continue;
    }
    campos[chave] = valor;
  }
  if (campos.uf) {
    campos.uf = campos.uf.toUpperCase();
    if (!UFS.includes(campos.uf)) erros.push("UF: sigla inv\xE1lida");
  }
  if (campos.whatsapp) {
    const n = normalizarWhatsapp(campos.whatsapp);
    if (!n) erros.push("WhatsApp: use DDD + n\xFAmero, ex.: (47) 99999-0000");
    else campos.whatsapp = n;
  }
  if (campos.instagram) {
    campos.instagram = campos.instagram.replace(/^@/, "");
    if (!INSTAGRAM.test(campos.instagram)) erros.push("Instagram: s\xF3 o usu\xE1rio, sem espa\xE7o");
  }
  if (campos.referencias) {
    const links = campos.referencias.split(/\s+/).filter(Boolean);
    if (links.length > 3) erros.push("Sites de refer\xEAncia: no m\xE1ximo 3");
    else if (!links.every((l) => {
      try {
        return /^https?:$/.test(new URL(l).protocol);
      } catch {
        return false;
      }
    })) {
      erros.push("Sites de refer\xEAncia: links completos, come\xE7ando com https://");
    } else campos.referencias = links.join("\n");
  }
  const email = limpar(entrada.email);
  if (!EMAIL.test(email) || email.length > 254) erros.push("E-mail: inv\xE1lido");
  const aceite = entrada.lgpd;
  if (!(aceite === true || aceite === "on" || aceite === "sim")) erros.push("LGPD: \xE9 preciso aceitar o uso dos dados para o or\xE7amento");
  const slug = campos.nome ? slugificar(campos.nome) : "";
  if (campos.nome && slug.length < 3) erros.push("Nome do neg\xF3cio: precisa de pelo menos 3 letras ou n\xFAmeros");
  if (erros.length) return { ok: false, erros };
  return { ok: true, pedido: { slug, campos, email } };
}
__name(validarPedido, "validarPedido");
function corpoIssue({ campos, email }) {
  const blocos = Object.entries(CAMPOS2).map(([chave, [rotulo]]) => `### ${rotulo}

${campos[chave] ?? "_No response_"}`);
  blocos.push(`### Contato (e-mail)

${email}`);
  blocos.push("### Origem\n\nFormul\xE1rio p\xFAblico (Turnstile conferido). Confirme os dados com o cliente antes de publicar.");
  return blocos.join("\n\n") + "\n";
}
__name(corpoIssue, "corpoIssue");

// src/pagina.mjs
var esc = /* @__PURE__ */ __name((s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`), "esc");
var CSS = `:root{--tinta:#1d2430;--suave:#5b6472;--fundo:#f6f7f9;--cartao:#fff;--borda:#d6dae1;--cor:#0b5cad;--erro:#a3161c}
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
__name(casca, "casca");
var campo = /* @__PURE__ */ __name((nome, extra = "") => {
  const [rotulo, obrigatorio, max] = CAMPOS2[nome];
  return { rotulo: esc(rotulo), attrs: `id="${nome}" name="${nome}" maxlength="${max}"${obrigatorio ? " required" : ""}${extra}` };
}, "campo");
function paginaFormulario({ siteKey }) {
  const t = /* @__PURE__ */ __name((nome, dica = "", extra = "") => {
    const c = campo(nome, extra);
    return `<label for="${nome}">${c.rotulo}${dica ? ` <small>${esc(dica)}</small>` : ""}</label><input ${c.attrs}>`;
  }, "t");
  const a = /* @__PURE__ */ __name((nome, dica = "") => {
    const c = campo(nome);
    return `<label for="${nome}">${c.rotulo}${dica ? ` <small>${esc(dica)}</small>` : ""}</label><textarea ${c.attrs}></textarea>`;
  }, "a");
  const uf = campo("uf");
  return casca("Pedir um site", `<h1>Pe\xE7a o site do seu neg\xF3cio</h1>
<p class="sub">Preencha com os dados reais. A gente monta o site, confere com voc\xEA pelo WhatsApp e s\xF3 publica com o seu ok.</p>
<form method="post" action="/pedido">
${t("nome", "", ' autocomplete="organization"')}
${t("ramo", "ex.: fisioterapia, barbearia, contabilidade")}
<div class="linha"><div>${t("cidade", "", ' autocomplete="address-level2"')}</div>
<div><label for="uf">${uf.rotulo}</label><select id="uf" name="uf" required><option value=""></option>${UFS.map((u) => `<option>${u}</option>`).join("")}</select></div></div>
${t("whatsapp", "com DDD", ' inputmode="tel" autocomplete="tel" placeholder="(47) 99999-0000"')}
${a("servicos", "um por linha; pre\xE7o s\xF3 se quiser mostrar")}
${a("diferenciais")}
${t("endereco", "opcional", ' autocomplete="street-address"')}
${t("instagram", "s\xF3 o usu\xE1rio, sem @")}
${a("horario", "ex.: segunda a sexta, 8h \xE0s 18h")}
${a("referencias", "at\xE9 3 links de sites que voc\xEA gosta")}
${a("observacoes")}
<label for="email">E-mail para contato</label><input id="email" name="email" type="email" maxlength="254" required autocomplete="email">
<input class="mel" name="site" tabindex="-1" autocomplete="off" aria-hidden="true">
<label class="aceite"><input type="checkbox" name="lgpd" value="sim" required> Autorizo o uso destes dados para montar o or\xE7amento e o site, conforme a LGPD.</label>
<div class="cf-turnstile" data-sitekey="${esc(siteKey)}" data-language="pt-br" style="margin-top:16px"></div>
<button type="submit">Enviar pedido</button>
</form>
<script src="https://challenges.cloudflare.com/turnstile/v0/api.js" async defer><\/script>`);
}
__name(paginaFormulario, "paginaFormulario");
function paginaRecebido({ numero }) {
  return casca("Pedido recebido", `<div class="cartao"><h1>Pedido n\xBA ${esc(numero)} recebido</h1>
<p>Obrigado! Vamos montar o seu site e chamar voc\xEA no WhatsApp para conferir os dados antes de publicar.</p></div>`);
}
__name(paginaRecebido, "paginaRecebido");
function paginaErro({ erros }) {
  return casca("Revise o pedido", `<div class="cartao erros"><h1>Faltou ajustar</h1><ul>${erros.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>
<p><a href="/">Voltar ao formul\xE1rio</a> (use o bot\xE3o voltar do navegador para n\xE3o perder o que digitou).</p></div>`);
}
__name(paginaErro, "paginaErro");

// src/index.mjs
var TURNSTILE = "https://challenges.cloudflare.com/turnstile/v0/siteverify";
var LIMITE_CORPO = 32e3;
var html = /* @__PURE__ */ __name((corpo, status = 200) => new Response(corpo, {
  status,
  headers: {
    "content-type": "text/html; charset=utf-8",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; script-src https://challenges.cloudflare.com; frame-src https://challenges.cloudflare.com; form-action 'self'; base-uri 'none'"
  }
}), "html");
var json = /* @__PURE__ */ __name((dados, status = 200) => Response.json(dados, { status }), "json");
async function lerEntrada(req) {
  const tipo = req.headers.get("content-type") || "";
  if (tipo.includes("application/json")) return { dados: await req.json(), querJson: true };
  const form = await req.formData();
  return { dados: Object.fromEntries([...form.entries()].map(([k, v]) => [k, typeof v === "string" ? v : ""])), querJson: false };
}
__name(lerEntrada, "lerEntrada");
function criarWorker({ fetch: buscar = fetch } = {}) {
  async function turnstileOk(env, token, ip) {
    if (!token) return false;
    const corpo = new FormData();
    corpo.append("secret", env.TURNSTILE_SECRET);
    corpo.append("response", String(token));
    if (ip) corpo.append("remoteip", ip);
    const r = await buscar(TURNSTILE, { method: "POST", body: corpo });
    if (!r.ok) return false;
    return (await r.json()).success === true;
  }
  __name(turnstileOk, "turnstileOk");
  async function abrirIssue(env, pedido) {
    const r = await buscar(`https://api.github.com/repos/${env.REPOSITORIO}/issues`, {
      method: "POST",
      headers: {
        authorization: `Bearer ${env.GITHUB_TOKEN}`,
        accept: "application/vnd.github+json",
        "x-github-api-version": "2022-11-28",
        "user-agent": "fabrica-worker-pedidos",
        "content-type": "application/json"
      },
      body: JSON.stringify({ title: `Site: ${pedido.campos.nome}`, body: corpoIssue(pedido), labels: ["pedido-site"] })
    });
    if (r.status !== 201) throw new Error(`GitHub respondeu ${r.status}`);
    return (await r.json()).number;
  }
  __name(abrirIssue, "abrirIssue");
  return {
    /** @param {Request} req @param {Record<string,string>} env */
    async fetch(req, env) {
      const url = new URL(req.url);
      if (req.method === "GET" && (url.pathname === "/" || url.pathname === "/pedir")) {
        return html(paginaFormulario({ siteKey: env.TURNSTILE_SITE_KEY || "" }));
      }
      if (url.pathname !== "/pedido") return new Response("n\xE3o encontrado", { status: 404 });
      if (req.method !== "POST") return new Response("use POST", { status: 405, headers: { allow: "POST" } });
      const faltam = ["TURNSTILE_SECRET", "GITHUB_TOKEN", "REPOSITORIO"].filter((k) => !env[k]);
      if (faltam.length) return json({ erro: "pedidos fechados: Worker sem configura\xE7\xE3o" }, 503);
      if (Number(req.headers.get("content-length") || 0) > LIMITE_CORPO) return json({ erro: "pedido grande demais" }, 413);
      let entrada;
      try {
        entrada = await lerEntrada(req);
      } catch {
        return json({ erro: "corpo ileg\xEDvel" }, 400);
      }
      const { dados, querJson } = entrada;
      const responder = /* @__PURE__ */ __name((status, erros) => querJson ? json({ erros }, status) : html(paginaErro({ erros }), status), "responder");
      if (dados.site) return querJson ? json({ numero: 0 }, 202) : html(paginaRecebido({ numero: 0 }), 202);
      const v = validarPedido(dados);
      if (!v.ok) return responder(400, v.erros);
      const token = dados["cf-turnstile-response"] ?? dados.turnstile;
      if (!await turnstileOk(env, token, req.headers.get("cf-connecting-ip"))) {
        return responder(403, ["Verifica\xE7\xE3o anti-rob\xF4 falhou: recarregue a p\xE1gina e tente de novo"]);
      }
      let numero;
      try {
        numero = await abrirIssue(env, v.pedido);
      } catch {
        return responder(502, ["N\xE3o consegui registrar agora; tente de novo em alguns minutos"]);
      }
      return querJson ? json({ numero, slug: v.pedido.slug }, 201) : html(paginaRecebido({ numero }), 201);
    }
  };
}
__name(criarWorker, "criarWorker");
var src_default = criarWorker();

// ../node_modules/wrangler/templates/middleware/middleware-ensure-req-body-drained.ts
var drainBody = /* @__PURE__ */ __name(async (request, env, _ctx, middlewareCtx) => {
  try {
    return await middlewareCtx.next(request, env);
  } finally {
    try {
      if (request.body !== null && !request.bodyUsed) {
        const reader = request.body.getReader();
        while (!(await reader.read()).done) {
        }
      }
    } catch (e) {
      console.error("Failed to drain the unused request body.", e);
    }
  }
}, "drainBody");
var middleware_ensure_req_body_drained_default = drainBody;

// ../node_modules/wrangler/templates/middleware/middleware-miniflare3-json-error.ts
function reduceError(e) {
  return {
    name: e?.name,
    message: e?.message ?? String(e),
    stack: e?.stack,
    cause: e?.cause === void 0 ? void 0 : reduceError(e.cause)
  };
}
__name(reduceError, "reduceError");
var jsonError = /* @__PURE__ */ __name(async (request, env, _ctx, middlewareCtx) => {
  try {
    return await middlewareCtx.next(request, env);
  } catch (e) {
    const error = reduceError(e);
    const body = JSON.stringify(error);
    const headers = {
      "Content-Type": "application/json",
      "MF-Experimental-Error-Stack": "true"
    };
    const encoded = encodeURIComponent(body);
    if (encoded.length <= 8192) {
      headers["MF-Experimental-Error-Stack-Payload"] = encoded;
    }
    return new Response(body, { status: 500, headers });
  }
}, "jsonError");
var middleware_miniflare3_json_error_default = jsonError;

// .wrangler/tmp/bundle-7VC98f/middleware-insertion-facade.js
var __INTERNAL_WRANGLER_MIDDLEWARE__ = [
  middleware_ensure_req_body_drained_default,
  middleware_miniflare3_json_error_default
];
var middleware_insertion_facade_default = src_default;

// ../node_modules/wrangler/templates/middleware/common.ts
var __facade_middleware__ = [];
function __facade_register__(...args) {
  __facade_middleware__.push(...args.flat());
}
__name(__facade_register__, "__facade_register__");
function __facade_invokeChain__(request, env, ctx, dispatch, middlewareChain) {
  const [head, ...tail] = middlewareChain;
  const middlewareCtx = {
    dispatch,
    next(newRequest, newEnv) {
      return __facade_invokeChain__(newRequest, newEnv, ctx, dispatch, tail);
    }
  };
  return head(request, env, ctx, middlewareCtx);
}
__name(__facade_invokeChain__, "__facade_invokeChain__");
function __facade_invoke__(request, env, ctx, dispatch, finalMiddleware) {
  return __facade_invokeChain__(request, env, ctx, dispatch, [
    ...__facade_middleware__,
    finalMiddleware
  ]);
}
__name(__facade_invoke__, "__facade_invoke__");

// .wrangler/tmp/bundle-7VC98f/middleware-loader.entry.ts
var __Facade_ScheduledController__ = class ___Facade_ScheduledController__ {
  constructor(scheduledTime, cron, noRetry) {
    this.scheduledTime = scheduledTime;
    this.cron = cron;
    this.#noRetry = noRetry;
  }
  scheduledTime;
  cron;
  static {
    __name(this, "__Facade_ScheduledController__");
  }
  #noRetry;
  noRetry() {
    if (!(this instanceof ___Facade_ScheduledController__)) {
      throw new TypeError("Illegal invocation");
    }
    this.#noRetry();
  }
};
function wrapExportedHandler(worker) {
  if (__INTERNAL_WRANGLER_MIDDLEWARE__ === void 0 || __INTERNAL_WRANGLER_MIDDLEWARE__.length === 0) {
    return worker;
  }
  for (const middleware of __INTERNAL_WRANGLER_MIDDLEWARE__) {
    __facade_register__(middleware);
  }
  const fetchDispatcher = /* @__PURE__ */ __name(function(request, env, ctx) {
    if (worker.fetch === void 0) {
      throw new Error("Handler does not export a fetch() function.");
    }
    return worker.fetch(request, env, ctx);
  }, "fetchDispatcher");
  return {
    ...worker,
    fetch(request, env, ctx) {
      const dispatcher = /* @__PURE__ */ __name(function(type, init) {
        if (type === "scheduled" && worker.scheduled !== void 0) {
          const controller = new __Facade_ScheduledController__(
            Date.now(),
            init.cron ?? "",
            () => {
            }
          );
          return worker.scheduled(controller, env, ctx);
        }
      }, "dispatcher");
      return __facade_invoke__(request, env, ctx, dispatcher, fetchDispatcher);
    }
  };
}
__name(wrapExportedHandler, "wrapExportedHandler");
function wrapWorkerEntrypoint(klass) {
  if (__INTERNAL_WRANGLER_MIDDLEWARE__ === void 0 || __INTERNAL_WRANGLER_MIDDLEWARE__.length === 0) {
    return klass;
  }
  for (const middleware of __INTERNAL_WRANGLER_MIDDLEWARE__) {
    __facade_register__(middleware);
  }
  return class extends klass {
    #fetchDispatcher = /* @__PURE__ */ __name((request, env, ctx) => {
      this.env = env;
      this.ctx = ctx;
      if (super.fetch === void 0) {
        throw new Error("Entrypoint class does not define a fetch() function.");
      }
      return super.fetch(request);
    }, "#fetchDispatcher");
    #dispatcher = /* @__PURE__ */ __name((type, init) => {
      if (type === "scheduled" && super.scheduled !== void 0) {
        const controller = new __Facade_ScheduledController__(
          Date.now(),
          init.cron ?? "",
          () => {
          }
        );
        return super.scheduled(controller);
      }
    }, "#dispatcher");
    fetch(request) {
      return __facade_invoke__(
        request,
        this.env,
        this.ctx,
        this.#dispatcher,
        this.#fetchDispatcher
      );
    }
  };
}
__name(wrapWorkerEntrypoint, "wrapWorkerEntrypoint");
var WRAPPED_ENTRY;
if (typeof middleware_insertion_facade_default === "object") {
  WRAPPED_ENTRY = wrapExportedHandler(middleware_insertion_facade_default);
} else if (typeof middleware_insertion_facade_default === "function") {
  WRAPPED_ENTRY = wrapWorkerEntrypoint(middleware_insertion_facade_default);
}
var middleware_loader_entry_default = WRAPPED_ENTRY;
export {
  __INTERNAL_WRANGLER_MIDDLEWARE__,
  criarWorker,
  middleware_loader_entry_default as default
};
//# sourceMappingURL=index.js.map
