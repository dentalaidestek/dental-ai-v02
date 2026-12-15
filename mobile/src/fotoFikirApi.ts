// Foto Fikir mobil istemcisi: /api/foto-fikir uçları /api/mobile/v1 dışında
// olduğundan socialApi.ts'teki kendi istek yardımcısı deseni izlenir.
import { ApiError } from "./api";
import { revalidateSession } from './sessionExpiry';

const FF_SITE = "https://dentalai.tr";
const FF_BASE = FF_SITE + "/api/foto-fikir";

// Tek noktadan kullanıcı dostu hata metinleri: ekrana yalnızca bu kısa Türkçe
// cümleler çıkar. Durum kodu, adres, ham JSON gibi teknik detaylar yalnızca
// konsola yazılır (destek kaydı için); kullanıcıya asla gösterilmez.
export type FFErrorScope =
  | "bootstrap" | "ideas" | "slides" | "mevzuat" | "generate"
  | "ig" | "reels" | "history" | "download";
const FF_ERROR_COPY: Record<FFErrorScope, string> = {
  bootstrap: "Foto Fikir şu anda açılamadı. Lütfen tekrar deneyin.",
  ideas: "Öneriler şu anda hazırlanamadı. Lütfen tekrar deneyin.",
  slides: "Slayt metinleri şu anda hazırlanamadı. Lütfen tekrar deneyin.",
  mevzuat: "Mevzuat kontrolü şu anda tamamlanamadı. Lütfen tekrar deneyin.",
  generate: "Görsel şu anda oluşturulamadı. Lütfen tekrar deneyin.",
  ig: "Instagram planı şu anda hazırlanamadı. Lütfen tekrar deneyin.",
  reels: "Reels planı şu anda hazırlanamadı. Lütfen tekrar deneyin.",
  history: "Son işlemler şu anda alınamadı. Lütfen tekrar deneyin.",
  download: "Görsel indirilemedi. Lütfen tekrar deneyin.",
};
export function ffErrorCopy(scope: FFErrorScope): string {
  return FF_ERROR_COPY[scope] ?? "İşlem şu anda tamamlanamadı. Lütfen tekrar deneyin.";
}
// İstemci tarafı doğrulama hataları zaten kullanıcı dostudur; normalize
// bunlara dokunmaz. Geri kalan her hata kapsamın güvenli metnine çevrilir.
export class FFUserError extends ApiError {}
export function normalizeFFError(scope: FFErrorScope, error?: unknown): ApiError {
  if (error instanceof FFUserError) return error;
  const status = error instanceof ApiError && Number.isSafeInteger(error.status) ? error.status : 0;
  if (status === 401) return new ApiError(401, "Oturum gerekli.");
  if (error instanceof Error && error.message) console.warn("[foto-fikir] " + scope + ": " + error.message);
  return new ApiError(status, ffErrorCopy(scope));
}

export type FFStyle = { id: string; name: string; hint: string };
export type FFIdea = { title: string; angle: string; hook: string };
export type FFSlide = { headline: string; body: string; note?: string | null; role?: string | null };
export type FFStyleRecommendation = { style_id: string; reason: string };
export type FFCreativeAudit={kind:string;score:number;max:number;notes:string[];level:string};
export type FFMevzuatResult = { index: number; text: string; level: string; reason: string; suggestion: string; creative_alternative?: string };
export type FFJob = { id: number; kind: string; label: string; topic: string; created_at: string; image_url?: string | null; status: string };
export type FFQuota = { used: number; limit: number; period: string };
export type FFBootstrap = {
  profile: { display_name: string; unvan?: string | null; specialty?: string | null };
  styles: FFStyle[];
  quota: FFQuota;
  brand_kit?: { exists: boolean; photos_count: number; photos: string[] };
  recent: FFJob[];
  engine?: { text: boolean; image: boolean; mock: boolean };
  mock?: boolean;
  uyari?: string;
};
export type FFIdeasResult = { ideas: FFIdea[]; creative_audit?: FFCreativeAudit; tips?: string[]; mock?: boolean; uyari?: string };
export type FFSlidesResult = { slides: FFSlide[]; mock?: boolean; uyari?: string };
export type FFMevzuatCheckResult = { results: FFMevzuatResult[]; disclaimer: string };
export type FFGenerateResult = { job_id: string; image_url?: string | null; images: string[]; style: string; quota: FFQuota; style_recommendation?: FFStyleRecommendation; suggestion?: FFStyleRecommendation; creative_audit?: FFCreativeAudit; tips?: string[]; uretim_ms?: number; skipped?: number; failed_indices?: number[]; uyari?: string; provider_note?: string; mock?: boolean };
export type FFIgProfile = { bio: string; highlights: string[]; grid_plan: Array<{ idea: string; format: string }>; mock?: boolean; uyari?: string };
export type FFReelsShot = { plan?: string; kamera?: string; hareket?: string; isik?: string; overlay?: string; ses_ritim?: string };
export type FFReelsPlan = { hooks: string[]; senaryo: Array<{ aralik: string; metin: string; shot?: FFReelsShot }>; capcut_adimlari: string[]; tips?: string[]; mock?: boolean; uyari?: string };
export type FFHistory = { jobs: FFJob[] };

const ffCount = (v: unknown) => Number.isSafeInteger(v) && (v as number) >= 0;
async function ffRequest<T>(token: string, path: string, init: RequestInit = {}, scope: FFErrorScope): Promise<T> {
  const controller = new AbortController();
  // Görsel üretimi dakikalar sürebilir; yükleme kısa sınırda kalır.
  const deadlineMs = /\/generate-image$/.test(path) ? 600000 : 30000;
  const timeout = setTimeout(() => controller.abort(), deadlineMs);
  const externalSignal = init.signal;
  const abort = () => controller.abort();
  if (externalSignal?.aborted) controller.abort();
  else externalSignal?.addEventListener("abort", abort, { once: true });
  try {
    const response = await fetch(FF_BASE + path, {
      ...init,
      signal: controller.signal,
      credentials: "omit",
      headers: {
        Authorization: "Bearer " + token,
        ...(init.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
        ...init.headers,
      },
    });
    const raw = await response.text();
    let body: any;
    try { body = raw ? JSON.parse(raw) : {}; } catch {
      if (response.status === 401) await revalidateSession(token);
      throw normalizeFFError(scope, new ApiError(response.ok ? 502 : response.status, "Yanıt okunamadı."));
    }
    if (response.status === 401) {
      await revalidateSession(token);
      throw normalizeFFError(scope, new ApiError(401, "Oturum gerekli."));
    }
    if (response.ok && (!raw.trim() || !body || typeof body !== "object" || Array.isArray(body)))
      throw normalizeFFError(scope, new ApiError(502, "Yanıt doğrulanamadı."));
    if (!response.ok)
      throw normalizeFFError(scope, new ApiError(response.status, typeof body?.detail === "string" ? body.detail : "İşlem tamamlanamadı."));
    return body as T;
  } catch (error) {
    if (controller.signal.aborted && !externalSignal?.aborted && !(error instanceof ApiError))
      throw new FFUserError(408, "İşlem zaman aşımına uğradı. İnternet bağlantınızı kontrol edip tekrar deneyin.");
    if (error instanceof TypeError) throw new FFUserError(503, "İnternet bağlantısı kurulamadı. Bağlantınızı kontrol edip tekrar deneyin.");
    throw error;
  } finally {
    clearTimeout(timeout);
    externalSignal?.removeEventListener("abort", abort);
  }
}

// Görsel adresi yalnızca birinci taraf /uploads/foto_fikir/ yollarında yetkili
// başlıkla açılır; başka hiçbir adrese oturum belirteci gönderilmez.
export function ffImageSource(token: string, path: string): { uri: string; headers?: { Authorization: string } } {
  if (typeof path !== "string" || !path.startsWith("/uploads/foto_fikir/")) return { uri: path };
  return { uri: FF_SITE + path, headers: { Authorization: "Bearer " + token } };
}

export const getFFBootstrap = async (t: string): Promise<FFBootstrap> => {
  const r = await ffRequest<FFBootstrap>(t, "/bootstrap", {}, "bootstrap");
  if (!r?.profile || typeof r.profile.display_name !== "string" ||
    !Array.isArray(r.styles) || r.styles.some(s => !s || typeof s.id !== "string" || typeof s.name !== "string") ||
    !r.quota || !ffCount(r.quota.used) || !ffCount(r.quota.limit) ||
    !Array.isArray(r.recent))
    throw normalizeFFError("bootstrap", new ApiError(502, "Açılış bilgileri doğrulanamadı."));
  return r;
};
export const suggestFFIdeas = (t: string, topicHint: string) => {
  const topic = String(topicHint ?? "").trim();
  if (topic.length > 200) throw new FFUserError(400, "Konu ipucu en fazla 200 karakter olabilir.");
  return ffRequest<FFIdeasResult>(t, "/ideas", { method: "POST", body: JSON.stringify({ topic_hint: topic }) }, "ideas");
};
export const prepareFFSlides = (t: string, topic: string, slideCount = 5, tone = "bilgilendirici") => {
  const cleanTopic = String(topic ?? "").trim(), cleanTone = String(tone ?? "").trim();
  if (cleanTopic.length > 200 || cleanTone.length > 40) throw new FFUserError(400, "Konu veya ton çok uzun.");
  if (!Number.isSafeInteger(slideCount) || slideCount < 3 || slideCount > 8)
    throw new FFUserError(400, "Slayt sayısı 3 ile 8 arasında olmalı.");
  return ffRequest<FFSlidesResult>(t, "/slides", { method: "POST", body: JSON.stringify({ topic: cleanTopic, slide_count: slideCount, tone: cleanTone || "bilgilendirici" }) }, "slides");
};
export const checkFFMevzuat = (t: string, texts: string[]) => {
  const clean = (Array.isArray(texts) ? texts : []).map(v => String(v ?? "").trim()).filter(Boolean);
  if (!clean.length || clean.length > 12) throw new FFUserError(400, "Mevzuat kontrolü için 1 ile 12 arası metin gönderin.");
  if (clean.some(v => v.length > 300)) throw new FFUserError(400, "Kontrol metinleri en fazla 300 karakter olabilir.");
  return ffRequest<FFMevzuatCheckResult>(t, "/mevzuat-check", { method: "POST", body: JSON.stringify({ texts: clean }) }, "mevzuat");
};
export const generateFFImages = async (t: string, payload: { topic: string; styleId: string; slides: FFSlide[]; includeName: boolean }) => {
  const topic = String(payload?.topic ?? "").trim();
  const slides = (Array.isArray(payload?.slides) ? payload.slides : [])
    .map(s => ({ headline: String(s?.headline ?? "").trim().slice(0, 120), body: String(s?.body ?? "").trim().slice(0, 220) }))
    .filter(s => s.headline || s.body);
  if (!topic && !slides.length) throw new FFUserError(400, "Konu ve en az bir slayt metni gerekli.");
  if (slides.length > 8) throw new FFUserError(400, "En fazla 8 slayt gönderilebilir.");
  if (String(payload?.styleId ?? "").length > 60) throw new FFUserError(400, "Geçerli bir görsel stili seçin.");
  const r = await ffRequest<FFGenerateResult>(t, "/generate-image", {
    method: "POST",
    body: JSON.stringify({ topic, style_id: String(payload?.styleId ?? ""), slides, include_name: payload?.includeName === true }),
  }, "generate");
  if (!Array.isArray(r?.images) || !r.job_id || !r.quota || !ffCount(r.quota.used) || !ffCount(r.quota.limit))
    throw normalizeFFError("generate", new ApiError(502, "Görsel üretim yanıtı doğrulanamadı."));
  return r;
};
export const getFFIgProfile = (t: string) =>
  ffRequest<FFIgProfile>(t, "/ig-profile", { method: "POST", body: JSON.stringify({}) }, "ig");
export const getFFReelsPlan = (t: string, topic: string) => {
  const clean = String(topic ?? "").trim();
  if (!clean || clean.length > 200) throw new FFUserError(400, "Reels konusu gerekli.");
  return ffRequest<FFReelsPlan>(t, "/reels", { method: "POST", body: JSON.stringify({ topic: clean }) }, "reels");
};
export const getFFHistory = async (t: string): Promise<FFHistory> => {
  const r = await ffRequest<FFHistory>(t, "/history", {}, "history");
  if (!r || !Array.isArray(r.jobs)) throw normalizeFFError("history", new ApiError(502, "Son işlemler listesi doğrulanamadı."));
  return r;
};
