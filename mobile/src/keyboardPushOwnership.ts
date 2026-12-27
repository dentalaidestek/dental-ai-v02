/**
 * V97 klavye itme sahipliği: Stack sohbetleri (Vaka Görüşmesi, KlinikArkadaşım)
 * klavyeyi KENDİ composer'larıyla gerçek yükseklikte iter (V89 mekanizması,
 * V93'te cihazda KANITLANMIŞ itme). Bu ekran klavyenin sahibiyken App.tsx'teki
 * RootKeyboardShim kendini geri çeker (pad 0) — çift itme ('mesaj kutusu çok
 * zıplıyor', V93) böylece tamamen imkansız olur; shim, sahipliği olmayan diğer
 * tüm ekranlar (formlar, blog, sesli muayene) için aynen çalışmaya devam eder.
 * V94–V96'da shim tek iticiydi ama V89'un kendi teşhisi doğruydu: kök padding
 * Stack fragment'lerine güvenilir ulaşmaz — kullanıcı cihazında composer
 * klavyenin altında kaldı (V96 SS). V97: sohbetlerde ekran iter, shim dinlenir.
 */
let activeOwner = "";
export function setKeyboardPushOwner(owner: string) {
  activeOwner = typeof owner === "string" ? owner : "";
}
export function getKeyboardPushOwner(): string {
  return activeOwner;
}
export function clearKeyboardPushOwner(owner: string) {
  if (activeOwner === owner) activeOwner = "";
}
export default getKeyboardPushOwner;
