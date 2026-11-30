/**
 * A bare FastAPI 404 ("Not Found") means the requested route is not mounted.
 * A resource-level 404 carries a specific detail and must remain a normal
 * not-found response instead of being misreported as a server-version gap.
 */
export const MISSING_API_ROUTE_MESSAGE =
  "Bu özellik şu anda kullanılamıyor. Kayıtlarınız cihazda güvende; lütfen daha sonra tekrar deneyin.";

export function isMissingApiRoute404(error: unknown): boolean {
  if (!error || typeof error !== "object") return false;
  const value = error as { status?: unknown; message?: unknown };
  return value.status === 404 &&
    typeof value.message === "string" &&
    value.message.includes("şu anda kullanılamıyor");
}
