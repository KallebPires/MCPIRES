// @ts-check
// O JSON do cliente escolhe uma fonte pelo nome; a URL do Google Fonts sai
// daqui. Lista fechada para o molde nunca carregar fonte arbitrária (peso,
// licença e tempo de carregamento conhecidos).
export const FONTES = Object.freeze({
  "Inter": "Inter:wght@400;500;600;700;800",
  "Manrope": "Manrope:wght@400;500;600;700;800",
  "DM Sans": "DM+Sans:wght@400;500;600;700;800",
  "Encode Sans": "Encode+Sans:wght@400;500;600;700;800",
  "Playfair Display": "Playfair+Display:wght@400;600;700;800",
  "Lora": "Lora:wght@400;500;600;700",
  "Montserrat": "Montserrat:wght@400;500;600;700;800",
  "Poppins": "Poppins:wght@400;500;600;700;800",
});
export const NOMES_FONTES = /** @type {[string, ...string[]]} */ (Object.keys(FONTES));
