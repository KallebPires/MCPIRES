// @ts-check
// Contraste WCAG 2.x. Existe porque todo botão do molde é texto branco sobre a
// cor primária: uma cor clara demais vira botão ilegível sem ninguém notar.

/** @param {string} hex "#rrggbb" */
function luminancia(hex) {
  const canal = (i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * canal(1) + 0.7152 * canal(3) + 0.0722 * canal(5);
}

/** Razão de contraste entre duas cores hex, de 1 a 21. */
export function contraste(a, b) {
  const [l1, l2] = [luminancia(a), luminancia(b)].sort((x, y) => y - x);
  return (l1 + 0.05) / (l2 + 0.05);
}
