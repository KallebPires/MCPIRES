// @ts-check
// Foto por palavra-chave: Pexels primeiro (licença sem exigência de atribuição),
// Unsplash depois. Adaptado de apps/sites/resolve-image.mjs da referência, com
// duas mudanças: a chave vem de variável de ambiente (lá vinha do cofre local,
// que não existe na nuvem e fazia a busca falhar em silêncio) e "não achei" é
// erro alto, não página sem imagem.
import { erroAmbiente, erroExterno } from "./erros.mjs";

export function chavesDisponiveis() {
  return { pexels: process.env.PEXELS_API_KEY || null, unsplash: process.env.UNSPLASH_ACCESS_KEY || null };
}

async function pexels(chave, busca, fetchFn) {
  const r = await fetchFn(`https://api.pexels.com/v1/search?query=${encodeURIComponent(busca)}&per_page=1&orientation=landscape`, { headers: { Authorization: chave } });
  if (!r.ok) throw erroExterno(`Pexels respondeu ${r.status}`);
  const f = (await r.json()).photos?.[0];
  return f ? { url: f.src.large, alt: f.alt || busca, credito: f.photographer ? `${f.photographer} / Pexels` : "Pexels" } : null;
}

async function unsplash(chave, busca, fetchFn) {
  const r = await fetchFn(`https://api.unsplash.com/search/photos?query=${encodeURIComponent(busca)}&per_page=1&orientation=landscape`, { headers: { Authorization: `Client-ID ${chave}` } });
  if (!r.ok) throw erroExterno(`Unsplash respondeu ${r.status}`);
  const f = (await r.json()).results?.[0];
  return f ? { url: `${f.urls.raw}&w=1200&q=80&auto=format&fit=crop`, alt: f.alt_description || busca, credito: f.user?.name ? `${f.user.name} / Unsplash` : "Unsplash" } : null;
}

/** @returns {Promise<{url: string, alt: string, credito: string} | null>} */
export async function buscarFoto(busca, { fetchFn = fetch } = {}) {
  const { pexels: kp, unsplash: ku } = chavesDisponiveis();
  if (!kp && !ku) throw erroAmbiente("nenhuma chave de foto configurada", ["defina PEXELS_API_KEY (grátis em pexels.com/api) ou UNSPLASH_ACCESS_KEY"]);
  return (kp ? await pexels(kp, busca, fetchFn) : null) ?? (ku ? await unsplash(ku, busca, fetchFn) : null);
}
