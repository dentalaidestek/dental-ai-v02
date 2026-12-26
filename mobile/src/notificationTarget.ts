export type NativeNotificationRoute =
  | { screen: "ConsultationChat"; params: { id: number } }
  | { screen: "Consultations" }
  | { screen: "Patients"; params: { screen: "PatientDetail"; params: { id: number } } }
  | { screen: "Program" }
  | { screen: "ExpertDirectory" }
  | { screen: "ExpertManagement" }
  | { screen: "SupportRequests"; params: { ticketId?: number } }
  | { screen: "Notifications"; params: { noticeId: number } }
  | { screen: "SocialAdmin" }
  | { screen: "ClinicOffers", params: { tab: "received" } }
  | { screen: "ExpertProfile"; params: { id: number; postId?: number } };

export type NativeNotificationTarget =
  | { kind: "none" }
  | { kind: "unsupported"; path: string }
  | { kind: "navigate"; route: NativeNotificationRoute };

function positiveId(raw: string): number | null {
  if (!/^\d{1,15}$/.test(raw)) return null;
  const id = Number(raw);
  return Number.isSafeInteger(id) && id > 0 ? id : null;
}

function positivePushId(raw: unknown): number | null {
  if (typeof raw === "number") return Number.isSafeInteger(raw) && raw > 0 ? raw : null;
  if (typeof raw === "string") return positiveId(raw);
  return null;
}

/** Resolve only the minimal, server-authored Expo payloads used by mobile push. */
export function resolveExpoPushTarget(value: unknown): NativeNotificationTarget {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    return { kind: "unsupported", path: "push" };
  }
  const data = value as Record<string, unknown>;
  if (data.kind === "notification") {
    const noticeId = positivePushId(data.notice_id);
    return noticeId
      ? { kind: "navigate", route: { screen: "Notifications", params: { noticeId } } }
      : { kind: "unsupported", path: "push:notification" };
  }
  if (data.kind === "consultation") {
    const caseId = positivePushId(data.case_id);
    return caseId
      ? { kind: "navigate", route: { screen: "ConsultationChat", params: { id: caseId } } }
      : { kind: "unsupported", path: "push:consultation" };
  }
  return { kind: "unsupported", path: "push" };
}

function queryParam(raw: string, key: string): string | null {
  const start = raw.indexOf("?");
  if (start < 0) return null;
  const query = raw.slice(start + 1).split("#", 1)[0];
  for (const part of query.split("&")) {
    const separator = part.indexOf("=");
    const rawName = separator < 0 ? part : part.slice(0, separator);
    let name = rawName;
    try {
      name = decodeURIComponent(rawName.replace(/\+/g, " "));
    } catch {
      continue;
    }
    if (name !== key) continue;
    const rawValue = separator < 0 ? "" : part.slice(separator + 1);
    try {
      return decodeURIComponent(rawValue.replace(/\+/g, " "));
    } catch {
      return "";
    }
  }
  return null;
}

/** Resolve only known, same-origin web notification paths to real native screens. */
export function resolveNativeNotificationTarget(value: unknown): NativeNotificationTarget {
  if (value == null || value === "") return { kind: "none" };
  if (typeof value !== "string") return { kind: "unsupported", path: "" };
  const raw = value.trim();
  if (!raw) return { kind: "none" };
  if (!raw.startsWith("/") || raw.startsWith("//") || /[\\\u0000-\u001f\u007f]/.test(raw)) {
    return { kind: "unsupported", path: "" };
  }
  const separator = raw.search(/[?#]/);
  const path = (separator < 0 ? raw : raw.slice(0, separator)).replace(/\/+$/, "") || "/";

  const caseMatch = path.match(/^\/(?:expert-support\/cases|expert\/consultations|consultations|cases)\/(\d+)(?:\/messages)?$/);
  if (caseMatch) {
    const id = positiveId(caseMatch[1]);
    return id ? { kind: "navigate", route: { screen: "ConsultationChat", params: { id } } } : { kind: "unsupported", path };
  }
  const patientMatch = path.match(/^\/patients\/(\d+)(?:\/.*)?$/);
  if (patientMatch) {
    const id = positiveId(patientMatch[1]);
    return id ? { kind: "navigate", route: { screen: "Patients", params: { screen: "PatientDetail", params: { id } } } } : { kind: "unsupported", path };
  }
  // V90 (kullanıcı isteği): sosyal beğeni/yorum bildirimleri bu yolla gelir
  // (ör. /expert-support/expert/7?post=42). Önceden "hedef sayfa mobil uygulamada
  // yok" uyarısı veriyordu; artık uzman profilini ve varsa ilgili gönderiyi açar.
  const expertProfileMatch = path.match(/^\/expert-support\/expert\/(\d+)$/);
  if (expertProfileMatch) {
    const id = positiveId(expertProfileMatch[1]);
    if (!id) return { kind: "unsupported", path };
    const rawPostId = queryParam(raw, "post");
    const postId = rawPostId === null ? null : positiveId(rawPostId);
    if (rawPostId !== null && !postId) return { kind: "unsupported", path };
    const params: { id: number; postId?: number } = { id };
    if (postId) params.postId = postId;
    return { kind: "navigate", route: { screen: "ExpertProfile", params } };
  }
  if (path === "/consultations" || path === "/expert/consultations") {
    return { kind: "navigate", route: { screen: "Consultations" } };
  }
  if (path === "/expert-support/profile") {
    return { kind: "navigate", route: { screen: "ExpertManagement" } };
  }
  if (path === "/expert-support") {
    return { kind: "navigate", route: { screen: "ExpertDirectory" } };
  }
  if (path === "/support-request") {
    const rawTicketId = queryParam(raw, "ticket_id");
    if (rawTicketId === null) {
      return { kind: "navigate", route: { screen: "SupportRequests", params: {} } };
    }
    const ticketId = positiveId(rawTicketId);
    return ticketId
      ? { kind: "navigate", route: { screen: "SupportRequests", params: { ticketId } } }
      : { kind: "unsupported", path };
  }
  if (path === "/account/verification") {
    // The verification notice links to the admin panel login; the native
    // equivalent is the expert management screen.
    return { kind: "navigate", route: { screen: "ExpertManagement" } };
  }
  if ((path.startsWith("/admin") && path.includes("social")) || path === "/social") {
    return { kind: "navigate", route: { screen: "SocialAdmin" } };
  }
  if (path === "/program") {
    return { kind: "navigate", route: { screen: "Program" } };
  }
  if (path === "/clinic-network/offers") {
    return { kind: "navigate", route: { screen: "ClinicOffers", params: { tab: "received" } } };
  }
  return { kind: "unsupported", path };
}

/** V90 (kullanıcı isteği): yorum bildirimi gönderiyi VE yorum panelini açar;
 *  beğeni bildirimi yalnızca gönderiyi gösterir (panel elle açılır). */
export function socialNoticeOpensComments(value: unknown): boolean {
  if (typeof value !== "string") return false;
  const kind = value.trim().toUpperCase();
  return kind === "SOCIAL_COMMENT" || kind === "SOCIAL_COMMENT_REPLY";
}
