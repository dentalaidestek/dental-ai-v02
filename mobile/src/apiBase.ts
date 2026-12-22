// Mobil API uç adresleri ve oturum boyunca aktif uç.
// Ana adres (Cloudflare arkasında) cihazdan erişilemezse (IPv6 yolu, CDN
// engeli, DNS) istekler aynı servisin doğrudan ucuna yönlenir; bu durum
// modül düzeyinde hatırlanır. api katmanı buradan yazar, kendi fetch'i olan
// modüller (oturum yenileme, analiz, klinik) buradan okur.
export const API_BASE = "https://dentalai.tr/api/mobile/v1";
export const FALLBACK_API_BASE =
  "https://dental-ai-v02.onrender.com/api/mobile/v1";

let activeApiBase = API_BASE;

export function currentApiBase(): string {
  return activeApiBase;
}

export function isFallbackBaseActive(): boolean {
  return activeApiBase === FALLBACK_API_BASE;
}

export function switchToFallbackBase(): boolean {
  if (activeApiBase === FALLBACK_API_BASE) return false;
  activeApiBase = FALLBACK_API_BASE;
  return true;
}

// Çalışan ucun kökü: site bağlantıları (Siteyi Aç, Sitede Gör) bu adresten açılır.
export function activeBaseRoot(): string {
  return activeApiBase.replace(/\/api\/mobile\/v1\/?$/, "");
}
