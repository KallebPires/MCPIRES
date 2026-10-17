// @ts-check
// "Enviado" não é "entregue": depois do deploy, busca a URL pública e só
// aceita quando ela responde 200 com o hash do build que acabamos de publicar.
import { erroExterno } from "../erros.mjs";

const espera = (ms) => new Promise((ok) => setTimeout(ok, ms));

export async function conferir(url, hashEsperado, { fetchFn = fetch, tentativas = 10, intervaloMs = 6000 } = {}) {
  let ultimo = "sem resposta";
  for (let i = 1; i <= tentativas; i++) {
    try {
      const r = await fetchFn(url, { headers: { "cache-control": "no-cache" } });
      const html = await r.text();
      const hash = /<meta name="fabrica-build" content="([0-9a-f]+)">/.exec(html)?.[1] ?? null;
      if (r.status === 200 && (!hashEsperado || hash === hashEsperado)) return { url, status: r.status, hash, tentativas: i };
      ultimo = `status ${r.status}, hash ${hash ?? "ausente"}`;
    } catch (e) {
      ultimo = String(e).split("\n")[0];
    }
    if (i < tentativas) await espera(intervaloMs);
  }
  throw erroExterno(`${url} não está servindo o build esperado`, [`esperado hash ${hashEsperado}`, `último: ${ultimo}`]);
}

/** O contrário: confirma que a URL deixou de servir o build (após despublicar). */
export async function conferirFora(url, hash, { fetchFn = fetch, tentativas = 10, intervaloMs = 6000 } = {}) {
  for (let i = 1; i <= tentativas; i++) {
    try {
      const r = await fetchFn(url, { headers: { "cache-control": "no-cache" } });
      const html = await r.text();
      if (r.status !== 200 || !html.includes(`content="${hash}"`)) return { url, fora: true, tentativas: i };
    } catch {
      return { url, fora: true, tentativas: i };
    }
    if (i < tentativas) await espera(intervaloMs);
  }
  throw erroExterno(`${url} ainda serve o build ${hash} depois de despublicar`);
}
