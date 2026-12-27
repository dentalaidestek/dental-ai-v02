"""Bounded FCM v1 direct transport (V96) — Android push without Expo credentials.

Expo's push service requires per-project FCM credentials that this project does
not have (robot tokens cannot read/upload credentials, and the provided service
account belongs to a different Google project). Direct FCM v1 sends need only a
service account key for THIS app's Firebase project, supplied through the
FCM_SERVICE_ACCOUNT_JSON environment variable (raw JSON or base64-encoded JSON).
Delivery stays privacy-bounded: fixed safe copy, route-only data, no clinical
or patient content ever leaves the service.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import re
import threading
import time

from urllib import error, request

logger = logging.getLogger(__name__)

FCM_SEND_URL = "https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
FCM_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
REQUEST_TIMEOUT_SECONDS = 8
TOKEN_CACHE_TTL_SECONDS = 45 * 60
MAX_FCM_DEVICE_TOKENS = 1000

_FCM_TOKEN_RE = re.compile(r"[A-Za-z0-9_\-:]{40,4096}")

_ACCESS_LOCK = threading.Lock()
_CACHED_TOKEN: dict[str, object] = {}

# V97: kullanıcı JSON'u hangi adla eklediğinden emin olamayız ('jsonu env'e
# ekledim') — deploy platformlarının en yaygın adlarının hepsi kabul edilir.
ENV_NAMES = (
    "FCM_SERVICE_ACCOUNT_JSON",
    "FIREBASE_SERVICE_ACCOUNT_JSON",
    "GOOGLE_SERVICE_ACCOUNT_JSON",
    "FIREBASE_SERVICE_ACCOUNT",
    "FIREBASE_ADMIN_SDK_JSON",
    "FIREBASE_ADMIN_JSON",
    "FIREBASE_CREDENTIALS_JSON",
    "GOOGLE_CREDENTIALS_JSON",
    "GOOGLE_APPLICATION_CREDENTIALS_JSON",
)
# Dosya yolu taşıyan ortam değişkenleri (platformlar gizli dosya bağlayabilir).
FILE_ENV_NAMES = ("FIREBASE_SERVICE_ACCOUNT_FILE", "GOOGLE_APPLICATION_CREDENTIALS")


class FcmNotConfigured(RuntimeError):
    """Raised when direct FCM has no usable service account configured."""


def _load_service_account() -> dict:
    raw = ""
    source = ""
    for name in ENV_NAMES:
        raw = os.getenv(name, "").strip()
        if raw:
            source = name
            break
    if not raw:
        for name in FILE_ENV_NAMES:
            path = os.getenv(name, "").strip()
            if not path:
                continue
            try:
                with open(path, "r", encoding="utf-8") as handle:
                    raw = handle.read().strip()
            except OSError:
                logger.warning("FCM service account file %s could not be read", name)
                continue
            if raw:
                source = name
                break
    if not raw:
        return {}
    account = {}
    try:
        account = json.loads(raw)
    except ValueError:
        try:
            decoded = base64.b64decode(raw, validate=True).decode("utf-8")
            account = json.loads(decoded)
        except Exception:
            logger.warning("FCM service account env var %s is neither JSON nor base64 JSON", source)
            return {}
    if not isinstance(account, dict):
        logger.warning("FCM service account %s did not decode to a JSON object", source)
        return {}
    # V97: bazı platform panelleri gerçek satır sonlarını '\\n' olarak saklar;
    # RS256 imzası gerçek satır sonu ister. Literal kaçış karakterlerini onar.
    private_key = account.get("private_key")
    if isinstance(private_key, str) and "\\n" in private_key and "\n" not in private_key:
        account["private_key"] = private_key.replace("\\n", "\n")
    return account


def is_configured() -> bool:
    account = _load_service_account()
    return bool(
        isinstance(account.get("project_id"), str)
        and account["project_id"].strip()
        and isinstance(account.get("client_email"), str)
        and account["client_email"].strip()
        and isinstance(account.get("private_key"), str)
        and "PRIVATE KEY" in account["private_key"]
        and isinstance(account.get("token_uri"), str)
    )


def is_valid_fcm_token(token: object) -> bool:
    return isinstance(token, str) and bool(_FCM_TOKEN_RE.fullmatch(token))


def _mint_access_token(account: dict) -> str:
    """OAuth2 JWT-bearer grant using only stdlib + the already-installed
    cryptography package (pulled in by pypdf[crypto]/pywebpush)."""
    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding
    except ImportError:  # pragma: no cover - environment regression guard
        raise FcmNotConfigured("cryptography package unavailable; FCM direct transport disabled")

    def b64url(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

    now = int(time.time())
    header = b64url(json.dumps({"alg": "RS256", "typ": "JWT"}).encode("utf-8"))
    claims = b64url(json.dumps({
        "iss": account["client_email"],
        "sub": account["client_email"],
        "aud": account["token_uri"],
        "scope": FCM_SCOPE,
        "iat": now,
        "exp": now + TOKEN_CACHE_TTL_SECONDS,
    }, separators=(",", ":")).encode("utf-8"))
    private_key = serialization.load_pem_private_key(account["private_key"].encode("utf-8"), password=None)
    signature = b64url(private_key.sign((header + "." + claims).encode("ascii"), padding.PKCS1v15(), hashes.SHA256()))
    assertion = header + "." + claims + "." + signature

    body = ("grant_type=urn:ietf:params:oauth:grant-type:jwt-bearer&assertion=" + assertion).encode("utf-8")
    req = request.Request(
        GOOGLE_TOKEN_URL, data=body, method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
    )
    with request.urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        payload = json.load(response)
    access_token = str(payload.get("access_token") or "")
    if not access_token:
        raise RuntimeError("Google OAuth response did not include an access token")
    return access_token


def _access_token(account: dict) -> str:
    global _CACHED_TOKEN
    now = time.time()
    with _ACCESS_LOCK:
        cached = _CACHED_TOKEN or {}
        if (
            cached.get("project") == account["project_id"]
            and isinstance(cached.get("expires_at"), float)
            and cached["expires_at"] > now + 60
            and isinstance(cached.get("token"), str)
        ):
            return cached["token"]
        token = _mint_access_token(account)
        _CACHED_TOKEN = {
            "project": account["project_id"],
            "token": token,
            "expires_at": now + TOKEN_CACHE_TTL_SECONDS,
        }
        return token


def _map_fcm_error(status: int, payload: dict) -> str:
    """Map FCM v1 error details onto the shared safe vocabulary."""
    details = payload.get("error", {}) if isinstance(payload.get("error"), dict) else {}
    fcm_status = str(details.get("status") or "")
    if status == 404 or "UNREGISTERED" in fcm_status or "NOT_FOUND" in fcm_status:
        return "DeviceNotRegistered"
    if status == 429 or "RESOURCE_EXHAUSTED" in fcm_status:
        return "MessageRateExceeded"
    if status == 403 and "SENDER_ID_MISMATCH" in fcm_status:
        return "MismatchSenderId"
    if status == 400 or "INVALID_ARGUMENT" in fcm_status:
        return "MessageTooBig"
    if status == 401 or "UNAUTHENTICATED" in fcm_status:
        return "InvalidCredentials"
    if status == 403:
        return "MismatchSenderId"
    return "TRANSPORT"


def send_fcm_tokens(tokens, *, title="Dental AI", body="Yeni bir bildiriminiz var.", data=None):
    """Send to raw Android FCM tokens; result shape matches the Expo transport
    (safe fingerprint-only ticket metadata) so receipt bookkeeping is shared.

    Direct FCM responses are authoritative and synchronous: an accepted message
    carries the provider message id, so no follow-up receipt polling exists and
    `ticket_id` stays None (the delivery is completed as DELIVERED immediately).
    """
    from app.mobile_push import _safe_notification_content, token_fingerprint

    account = _load_service_account()
    if not is_configured():
        return {"enabled": False, "sent": 0, "tickets": [], "errors": []}
    title, body = _safe_notification_content(title, body)
    safe_data = {str(key): str(value) for key, value in (data or {}).items() if isinstance(key, str)}

    unique, seen = [], set()
    for token in tokens:
        if not is_valid_fcm_token(token) or token in seen:
            continue
        seen.add(token)
        if len(unique) < MAX_FCM_DEVICE_TOKENS:
            unique.append(token)

    if not unique:
        return {"enabled": True, "sent": 0, "tickets": [], "errors": []}

    tickets, sent = [], 0
    access_token = None
    for token in unique:
        message = {
            "token": token,
            "notification": {"title": title, "body": body},
            "data": safe_data,
            "android": {"priority": "high", "notification": {"channel_id": "default", "sound": "default"}},
        }
        fingerprint = token_fingerprint(token)
        payload = None
        error_code = None
        # One automatic retry total, and only for a stale OAuth token (401).
        for attempt in range(2):
            try:
                if access_token is None:
                    access_token = _access_token(account)
                req = request.Request(
                    FCM_SEND_URL.format(project_id=account["project_id"]),
                    data=json.dumps({"message": message}).encode("utf-8"),
                    method="POST",
                    headers={
                        "Authorization": "Bearer " + access_token,
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                    },
                )
                with request.urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                    payload = json.load(response)
                error_code = None
                break
            except error.HTTPError as exc:
                try:
                    payload = json.load(exc)
                except Exception:
                    payload = None
                if exc.code == 401 and attempt == 0 and access_token is not None:
                    global _CACHED_TOKEN
                    with _ACCESS_LOCK:
                        _CACHED_TOKEN = {}
                    access_token = None
                    continue
                error_code = _map_fcm_error(exc.code, payload if isinstance(payload, dict) else {})
                break
            except Exception as exc:
                # Network timeouts may happen after FCM accepted the message;
                # never auto-resend (duplicate notifications are worse than a miss).
                logger.warning("FCM direct send failed for one token: %s", type(exc).__name__)
                error_code = "TRANSPORT_UNCERTAIN"
                break
        if error_code is None and isinstance(payload, dict) and payload.get("name"):
            sent += 1
            tickets.append({"token_fingerprint": fingerprint, "status": "ok", "ticket_id": None, "error_code": None})
        else:
            tickets.append({
                "token_fingerprint": fingerprint,
                "status": "error",
                "ticket_id": None,
                "error_code": error_code or "TRANSPORT",
            })
    return {"enabled": True, "sent": sent, "tickets": tickets, "errors": []}
