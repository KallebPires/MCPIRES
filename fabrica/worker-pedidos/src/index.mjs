// @ts-check
// Worker do formulário de pedido (SPEC §7.3): GET / mostra o formulário, POST
// /pedido valida, confere o Turnstile e abre a issue "pedido-site", que a
// esteira pedido-site.yml transforma em PR. Sem segredo configurado o Worker
// recusa (503) em vez de aceitar sem anti-spam: cada pedido gasta agente.
import { corpoIssue, validarPedido } from "./pedido.mjs";
import { paginaErro, paginaFormulario, paginaRecebido } from "./pagina.mjs";

const TURNSTILE = "https://challenges.cloudflare.com/turnstile/v0/siteverify";
const LIMITE_CORPO = 32_000;

const html = (corpo, status = 200) => new Response(corpo, {
  status,
  headers: {
    "content-type": "text/html; charset=utf-8",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; script-src https://challenges.cloudflare.com; frame-src https://challenges.cloudflare.com; form-action 'self'; base-uri 'none'",
  },
});
const json = (dados, status = 200) => Response.json(dados, { status });

/** Lê formulário (navegador) ou JSON (API). */
async function lerEntrada(req) {
  const tipo = req.headers.get("content-type") || "";
  if (tipo.includes("application/json")) return { dados: await req.json(), querJson: true };
  const form = await req.formData();
  return { dados: Object.fromEntries([...form.entries()].map(([k, v]) => [k, typeof v === "string" ? v : ""])), querJson: false };
}

/**
 * @param {{ fetch?: typeof fetch }} [deps] fetch injetável: o teste roda sem rede.
 */
export function criarWorker({ fetch: buscar = fetch } = {}) {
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

  async function abrirIssue(env, pedido) {
    const r = await buscar(`https://api.github.com/repos/${env.REPOSITORIO}/issues`, {
      method: "POST",
      headers: {
        authorization: `Bearer ${env.GITHUB_TOKEN}`,
        accept: "application/vnd.github+json",
        "x-github-api-version": "2022-11-28",
        "user-agent": "fabrica-worker-pedidos",
        "content-type": "application/json",
      },
      body: JSON.stringify({ title: `Site: ${pedido.campos.nome}`, body: corpoIssue(pedido), labels: ["pedido-site"] }),
    });
    if (r.status !== 201) throw new Error(`GitHub respondeu ${r.status}`);
    return (await r.json()).number;
  }

  return {
    /** @param {Request} req @param {Record<string,string>} env */
    async fetch(req, env) {
      const url = new URL(req.url);
      if (req.method === "GET" && (url.pathname === "/" || url.pathname === "/pedir")) {
        return html(paginaFormulario({ siteKey: env.TURNSTILE_SITE_KEY || "" }));
      }
      if (url.pathname !== "/pedido") return new Response("não encontrado", { status: 404 });
      if (req.method !== "POST") return new Response("use POST", { status: 405, headers: { allow: "POST" } });

      const faltam = ["TURNSTILE_SECRET", "GITHUB_TOKEN", "REPOSITORIO"].filter((k) => !env[k]);
      if (faltam.length) return json({ erro: "pedidos fechados: Worker sem configuração" }, 503);
      if (Number(req.headers.get("content-length") || 0) > LIMITE_CORPO) return json({ erro: "pedido grande demais" }, 413);

      let entrada;
      try { entrada = await lerEntrada(req); } catch { return json({ erro: "corpo ilegível" }, 400); }
      const { dados, querJson } = entrada;
      const responder = (status, erros) => (querJson ? json({ erros }, status) : html(paginaErro({ erros }), status));

      // Campo-isca: invisível para gente, robô preenche. Responde como sucesso para não ensinar o robô.
      if (dados.site) return querJson ? json({ numero: 0 }, 202) : html(paginaRecebido({ numero: 0 }), 202);

      const v = validarPedido(dados);
      if (!v.ok) return responder(400, v.erros);
      const token = dados["cf-turnstile-response"] ?? dados.turnstile;
      if (!(await turnstileOk(env, token, req.headers.get("cf-connecting-ip")))) {
        return responder(403, ["Verificação anti-robô falhou: recarregue a página e tente de novo"]);
      }
      let numero;
      try { numero = await abrirIssue(env, v.pedido); } catch { return responder(502, ["Não consegui registrar agora; tente de novo em alguns minutos"]); }
      return querJson ? json({ numero, slug: v.pedido.slug }, 201) : html(paginaRecebido({ numero }), 201);
    },
  };
}

export default criarWorker();
