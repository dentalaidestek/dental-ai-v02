// V89: Instagram tarzı yanıt görünürlüğü — saf mantık, test edilebilir.
//
// Kullanıcı isteği (Instagram SS'i karşılaştırması): "her seferinde 5 yanıt
// gözüksün / son 10 yanıt gözüksün değil — Instagram'da bazen 8 yanıt
// gözüküyor bazen 3; bölüme sığabilen yanıt sayısı yanıt UZUNLUĞUNA göre
// değişiyor; kalanlar için 'daha fazlasını gör' var."
//
// Model: her yanıt satırı (avatar + ad + metin + meta) bir yükseklik
// harcadır. Kısa yanıt (tek satır metin) ~= AVATAR + meta çiftleri ≈ 52px;
// her ek metin satırı ≈ 18px; 'Yanıt → hedef' göstergesi ≈ 16px. Bölümün
// yükseklik bütçesi ekran yüksekliğinin sabit payıdır (~%58, min 420,
// max 560 — telefonlarda yorum paneli benzeri). Yükleme: sıradaki
// sayfalar bütçe doldurana kadar EKLENİR; bütçe dolunca kalan N için
// 'Daha fazlasını gör (N)' gösterilir. Böylece kısa yanıtlarda 8, uzun
// yanıtlarda 3 sığar — Instagram'daki gibi sabit sayı YOKTUR.
export type ReplyVisibilityInput = {
  // Görünür yanıt sayısı (0 = hiç yüklenmemiş).
  visibleCount: number;
  // Toplam yanıt sayısı (sunucu reply_count).
  totalCount: number;
  // Yanıt başına tahmini yükseklikler (px) — metin satır sayısından
  // üretilir; index 0 en eski / en üstteki.
  heights: number[];
  // Bölüm yükseklik bütçesi (px). Doğrudan verilmezse ekran oranından
  // türetilir (aşağıda budgetForWindow).
  budget?: number;
};
export type ReplyVisibility = {
  visibleCount: number;
  hiddenCount: number;
};
// Satır yükseklik modeli (SocialScreens ttCommentRow ölçüleri):
// dikey dolgu + ad satırı + metin + meta = baz ~52px; metin ~34 karakter/
// satır (16px font, satır yüksekliği 18px, genişlik ~%78); 'Yanıt →'
// satırı +16px. Bu katsayılar UI'da sabittir; testlerde bu modülle
// tutarlıdır.
export const REPLY_ROW_BASE = 52;
export const REPLY_ROW_LINE = 18;
export const REPLY_TO_LINE = 16;
export function estimateReplyRowHeight(textLength: number, opts?: { hasReplyTo?: boolean }): number {
  const lines = Math.max(1, Math.ceil(Math.max(0, textLength) / 34));
  return REPLY_ROW_BASE + (lines - 1) * REPLY_ROW_LINE + (opts?.hasReplyTo ? REPLY_TO_LINE : 0);
}
// Bölüm bütçesi: ekran yüksekliğinin %58'i — telefonda (720) 418, tablette
// (1024) 594; min 420, max 560. 'Daha fazlasını gör' satırına da yer bırak
// (32px).
export function budgetForWindow(windowHeight?: number): number {
  const h = Math.max(0, Number(windowHeight) || 720);
  const raw = h * 0.58;
  return Math.min(560, Math.max(420, Math.round(raw))) - 32;
}
// V91: OTOMATİK görünür sayı — thread açılınca/yanıt eklenince çağrılır.
// Kullanıcı isteği (V89'daki "Daha fazlasını gör (4→3→2→1)" kademeli
// sayacın kalkması): görünür sayı artık bir düğme turuna değil, doğrudan
// BÖLÜM ALANINA bağlanır — alan (bütçe) ne kadar yanıt sığıyorsa o kadar
// yanıt OTOMATİK görünür. Kademeli "4→3→2→1" sayacı ve 'Daha fazlasını
// gör' düğmesi YOKTUR; sığmayan yanıtlar için daha fazla sayfa çekilir
// (sonsuz akış — SocialScreens more() zinciri) ve görünür sayı alan
// büyüdükçe/yanıt silindikçe kendiliğinden yeniden hesaplanır.
//
// expandVisible'dan farkı: o mevcut görünürlüğü koruyup ÜZERİNE ekler
// (düğme turları için); bu fonksiyon her çağrıda bütçeyi BAŞTAN sayar —
// min(current, budget-fit) değil SAF budget-fit. visibleCount parametresi
// yalnızca "hiç azaltma" koruması içindir: otomatik yeniden hesap, elle
// açılmış görünürlüğü asla geri çekmez (Instagram paritesi: satırlar
// kullanıcı kaydırdıkça açıldı, kapanmaz).
export function autoVisibleCount(input: Omit<ReplyVisibilityInput, "visibleCount"> & { visibleCount?: number }): ReplyVisibility {
  const total = Math.max(0, Math.floor(Number(input.totalCount) || 0));
  const floor = Math.max(0, Math.floor(Number(input.visibleCount) || 0));
  const budget = Math.max(120, Math.floor(Number(input.budget ?? budgetForWindow()) || 0));
  const heights = Array.isArray(input.heights) ? input.heights : [];
  // SAVUNMA: heights dizisi totalCount'ı kapsamıyorsa (eksik mock, bayat
  // çağrı alanı) tahmine güvenilmez — FALLBACK olarak hepsi görünür.
  // expandVisible'ın 'at least one row' kuralı burada 'all or fit' olur;
  // yanıt asla tahmin hatası yüzünden GİZLENMEZ (V89 fallback sözleşmesi).
  if (heights.length < total) return { visibleCount: Math.max(floor, total), hiddenCount: 0 };
  let visible = 0, used = 0;
  while (visible < total) {
    const h = Math.max(REPLY_ROW_BASE, Number(heights[visible]) || REPLY_ROW_BASE);
    if (visible > 0 && used + h > budget) break;
    used += h;
    visible++;
  }
  return { visibleCount: Math.max(floor, visible), hiddenCount: Math.max(0, total - Math.max(floor, visible)) };
}

// Kademeli yükleme: mevcut görünür sayıdan devam ederek bütçeye kadar
// EKLER (Instagram'da 'daha fazlasını gör' her basışta bütçe yeniden
// dolar). Ekran boyutu değişirse (dönme) bütçe yeniden hesaplanır ama
// görünür sayı hiç azalmaz — daraltma yok.
// V91: arayüzde kademeli düğme kalktı; expandVisible test sözleşmelerinde
// ve geriye dönük uyumlulukta (eski çağrı alanları) yaşamaya devam eder.
export function expandVisible(input: ReplyVisibilityInput): ReplyVisibility {
  const total = Math.max(0, Math.floor(Number(input.totalCount) || 0));
  let visible = Math.max(0, Math.floor(Number(input.visibleCount) || 0));
  if (visible >= total) return { visibleCount: total, hiddenCount: 0 };
  const budget = Math.max(120, Math.floor(Number(input.budget ?? budgetForWindow()) || 0));
  const heights = Array.isArray(input.heights) ? input.heights : [];
  let used = 0;
  // Yeni eklenen satırların toplamı bütçeyi AŞMADIĞI sürece ekle; en az
  // bir satır eklenir (boş genişleme dönüşü boşa basışmasın).
  let added = 0;
  while (visible < total) {
    const h = Math.max(REPLY_ROW_BASE, Number(heights[visible]) || REPLY_ROW_BASE);
    if (added > 0 && used + h > budget) break;
    used += h;
    visible++;
    added++;
  }
  return { visibleCount: visible, hiddenCount: Math.max(0, total - visible) };
}
// Sunucudan gelen sayfalama sayısı ile uyum: istemci 10'lu sayfalarla
// çeker; expandVisible bu sayfalardan kaç tanesinin görüntüleneceğine
// karar verir. fetched >= visibleCount olmalı; sayfa sınırında kalırsa
// visibleCount fetched'e kadar büyütülür (satır yarıda kesilmez).
export function clampToFetched(visibleCount: number, fetchedCount: number): number {
  return Math.min(Math.max(0, Math.floor(visibleCount || 0)), Math.max(0, Math.floor(fetchedCount || 0)));
}
