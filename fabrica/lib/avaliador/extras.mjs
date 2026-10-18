// Medidas que a heurística da referência não tem e que a SPEC §6 exige:
// onde estão os links de WhatsApp e qual hash de build a página declara.
// Roda dentro da página (page.evaluate), então devolve só JSON.
export const MEDIR_EXTRAS = `(() => {
  const H = window.innerHeight;
  const vis = (el) => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el); return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none"; };
  // O servidor local da avaliação reescreve todo https:// para /_ext/<base64url>;
  // decodifica para achar o destino real do link.
  const real = (href) => {
    const m = /\\/_ext\\/([A-Za-z0-9_-]+)/.exec(href);
    if (!m) return href;
    const b = m[1].replace(/-/g, "+").replace(/_/g, "/");
    return decodeURIComponent(escape(atob(b + "=".repeat((4 - b.length % 4) % 4))));
  };
  const wa = [...document.querySelectorAll("a[href]")].filter((a) => real(a.href).startsWith("https://wa.me/"));
  const numeros = [...new Set(wa.map((a) => new URL(real(a.href)).pathname.replace(/\\//g, "")))];
  const topoWa = wa.filter(vis).map((a) => Math.round(a.getBoundingClientRect().top + window.scrollY));
  return {
    alturaTela: H,
    waNumeros: numeros,
    waTotal: wa.length,
    waMenorTopo: topoWa.length ? Math.min(...topoWa) : null,
    hashPagina: document.querySelector('meta[name="fabrica-build"]')?.content ?? null,
  };
})()`;
