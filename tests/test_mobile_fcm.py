"""V96 direct FCM v1 transport, raw-token registration and transport-aware receipts.

The Expo push service has no FCM credentials for this app's Firebase project
(dentalai-ae6ba), so Android pushes die at the Expo->FCM hop with
InvalidCredentials. These tests pin the direct FCM v1 path end to end:
service-account config discovery, raw Android token registration, transport
selection in delivery reservation, synchronous DELIVERED completion and the
transport-aware dead-token retirement. All network responses are mocked and no
credential material is ever printed or stored.
"""
import base64
import json
import secrets
import uuid
from datetime import timedelta
from unittest.mock import patch

import pytest
from sqlmodel import Session, SQLModel, create_engine, select

try:
    from fastapi.testclient import TestClient
except RuntimeError:
    TestClient = None

from app import main, mobile_api
from app.mobile_push import SAFE_PUSH_BODIES, token_fingerprint
from app.mobile_push_receipts import (
    complete_mobile_push_deliveries,
    poll_due_mobile_push_receipts,
    reserve_mobile_push_deliveries,
)


FAKE_FCM_TOKEN = "fcmA" + "A" * 148


def _synthetic_account():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_key = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("utf-8")
    return {
        "type": "service_account",
        "project_id": "dentalai-ae6ba-test",
        "private_key": private_key,
        "client_email": "test@dentalai-ae6ba-test.iam.gserviceaccount.com",
        "token_uri": "https://oauth2.googleapis.com/token",
    }


class _Response:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, *_):
        return json.dumps(self.payload).encode("utf-8")


from urllib.error import HTTPError  # noqa: E402


def _http_error(status, payload):
    import io

    return HTTPError("https://fcm.googleapis.test", status, "err", {}, io.BytesIO(json.dumps(payload).encode("utf-8")))


@pytest.fixture()
def account(monkeypatch):
    data = _synthetic_account()
    monkeypatch.setenv("FCM_SERVICE_ACCOUNT_JSON", json.dumps(data))
    return data


def test_config_discovers_raw_json_base64_and_reports_missing(monkeypatch, account):
    from app.mobile_fcm import is_configured

    assert is_configured() is True
    monkeypatch.setenv("FCM_SERVICE_ACCOUNT_JSON", base64.b64encode(json.dumps(account).encode("utf-8")).decode("ascii"))
    assert is_configured() is True
    monkeypatch.setenv("FCM_SERVICE_ACCOUNT_JSON", "not-json{{")
    assert is_configured() is False
    monkeypatch.delenv("FCM_SERVICE_ACCOUNT_JSON", raising=False)
    assert is_configured() is False


def test_fcm_token_shape_is_strict():
    from app.mobile_fcm import is_valid_fcm_token

    assert is_valid_fcm_token(FAKE_FCM_TOKEN) is True
    assert is_valid_fcm_token(None) is False
    assert is_valid_fcm_token("short-token") is False
    assert is_valid_fcm_token("ExpoPushToken[abcdefgh12345678]") is False
    assert is_valid_fcm_token(FAKE_FCM_TOKEN + "!") is False


def _send(monkeypatch, account, responses):
    """Run send_fcm_tokens with a scripted provider; returns (result, requests)."""
    from app import mobile_fcm

    requests = []

    def fake_open(req, timeout):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        raw_body = req.data.decode("utf-8") if req.data else ""
        if raw_body.startswith("{"):
            body = json.loads(raw_body)
        else:
            body = raw_body  # OAuth token mint posts form-encoded data, not JSON
        requests.append((url, body, dict(req.headers)))
        if "oauth2.googleapis.com" in url:
            return _Response({"access_token": "ya29.test-token", "expires_in": 3600})
        handler = responses.pop(0)
        if isinstance(handler, Exception):
            raise handler
        return handler

    monkeypatch.setattr(mobile_fcm.request, "urlopen", fake_open)
    mobile_fcm._CACHED_TOKEN.clear()
    return mobile_fcm.send_fcm_tokens([FAKE_FCM_TOKEN], title="Dental AI", body="Yeni bir bildiriminiz var.", data={"kind": "notification", "notice_id": 7}), requests


def test_direct_send_success_is_delivered_and_stores_no_raw_token(monkeypatch, account):
    result, requests = _send(monkeypatch, account, [_Response({"name": "projects/x/messages/0:1"})])

    assert result["enabled"] is True
    assert result["sent"] == 1
    ticket = result["tickets"][0]
    assert ticket["status"] == "ok"
    assert ticket["ticket_id"] is None  # synchronous delivery: nothing to poll
    assert ticket["token_fingerprint"] == token_fingerprint(FAKE_FCM_TOKEN)
    assert FAKE_FCM_TOKEN not in json.dumps(result)
    message = requests[1][1]["message"]
    assert message["token"] == FAKE_FCM_TOKEN  # transient request only
    assert message["notification"]["title"] == "Dental AI"
    assert message["notification"]["body"] == "Yeni bir bildiriminiz var."
    assert message["data"] == {"kind": "notification", "notice_id": "7"}


def test_direct_send_maps_provider_errors_to_safe_vocabulary(monkeypatch, account):
    cases = [
        (_http_error(404, {"error": {"status": "UNREGISTERED"}}), "DeviceNotRegistered"),
        (_http_error(403, {"error": {"status": "SENDER_ID_MISMATCH"}}), "MismatchSenderId"),
        (_http_error(429, {"error": {"status": "RESOURCE_EXHAUSTED"}}), "MessageRateExceeded"),
        (_http_error(400, {"error": {"status": "INVALID_ARGUMENT"}}), "MessageTooBig"),
    ]
    from app.mobile_fcm import send_fcm_tokens

    for response, expected in cases:
        def fake_open(req, timeout, _response=response):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if "oauth2.googleapis.com" in url:
                return _Response({"access_token": "ya29.test-token", "expires_in": 3600})
            raise _response

        with patch("app.mobile_fcm.request.urlopen", side_effect=fake_open):
            app = __import__("app.mobile_fcm", fromlist=["x"])
            app._CACHED_TOKEN.clear()
            result = send_fcm_tokens([FAKE_FCM_TOKEN])
        assert result["tickets"][0]["status"] == "error"
        assert result["tickets"][0]["error_code"] == expected


def test_direct_send_timeout_is_uncertain_and_never_resent(monkeypatch, account):
    import socket

    result, requests = _send(monkeypatch, account, [socket.timeout("timed out")])

    assert result["tickets"][0]["error_code"] == "TRANSPORT_UNCERTAIN"
    # Exactly one send attempt: mint + single POST; no blind retry after a timeout.
    assert len(requests) == 2


def test_unknown_body_falls_back_to_generic_vocabulary_line(monkeypatch, account):
    result, requests = _send(monkeypatch, account, [_Response({"name": "projects/x/messages/0:2"})])
    captured = requests[1][1]["message"]
    assert captured["notification"]["title"] == "Dental AI"
    assert captured["notification"]["body"] == "Yeni bir bildiriminiz var."  # from _send default


def test_web_push_copy_vocabulary_is_mobile_safe():
    """Every outbound copy the classifier can produce must be inside the fixed
    mobile-safe vocabulary (unknown types fall back to the same generic line)."""
    from app.main import _web_push_copy

    notice_types = [
        "PROGRAM_REMINDER", "SUPPORT_MESSAGE", "SUPPORT_TICKET_UPDATE", "REPORT_UPDATE",
        "CONSULTATION_REQUEST", "CONSULTATION_PROPOSAL", "CONSULTATION_DEADLINE_WARNING",
        "CONSULTATION_REQUEST_EXPIRED", "EXPERT_CAPACITY_FULL", "EXPERT_CAPACITY_AVAILABLE",
        "EXPERT_TITLE_CHANGE_SUBMITTED", "EXPERT_TITLE_CHANGE_APPROVE", "EXPERT_TITLE_CHANGE_REJECT",
        "CONSULTATION_COMPLETION_CONFIRMATION", "CONSULTATION_COMPLETED", "SOCIAL_POST_LIKE",
        "SOCIAL_COMMENT", "SOCIAL_COMMENT_LIKE", "SOCIAL_MODERATION_APPROVED",
        "SOCIAL_MODERATION_REJECTED", "SOCIAL_REVIEW_REQUIRED", "CLINIC_NETWORK",
        "CONSULTATION_ACCEPTED", "CONSULTATION_REJECTED", "EXPERT_AVAILABLE",
        "ADMIN", "ADMIN_BROADCAST", "SUPPORT_TICKET_REPORT", "TOTALLY_UNKNOWN_TYPE",
    ]
    for kind in notice_types:
        assert _web_push_copy(kind) in SAFE_PUSH_BODIES, kind
    assert _web_push_copy(None) in SAFE_PUSH_BODIES
    # The two historic mobile-specific lines stay shippable too.
    assert "Yeni bir bildiriminiz var." in SAFE_PUSH_BODIES
    assert "Yeni bir uzman mesajınız var." in SAFE_PUSH_BODIES


def test_notice_type_bodies_cover_social_and_consultation_flows():
    from app.main import _web_push_copy

    assert _web_push_copy("SOCIAL_POST_LIKE") == "Gönderiniz beğenildi."
    assert _web_push_copy("SOCIAL_COMMENT") == "Gönderinize yeni bir yorum yapıldı."
    assert _web_push_copy("SOCIAL_COMMENT_LIKE") == "Yorumunuza yeni bir beğeni geldi."
    assert _web_push_copy("SOCIAL_MODERATION_APPROVED") == "İçerik moderasyon durumunuz güncellendi."
    assert _web_push_copy("SOCIAL_REVIEW_REQUIRED") == "Yeni bir içerik inceleme bildirimi var."
    assert _web_push_copy("CLINIC_NETWORK") == "KlinikArkadaşım akışınızda yeni bir bildirim var."
    assert _web_push_copy("CONSULTATION_ACCEPTED") == "Danışmanlık talebiniz kabul edildi."
    assert _web_push_copy("CONSULTATION_REJECTED") == "Danışmanlık talebiniz reddedildi."
    assert _web_push_copy("EXPERT_AVAILABLE") == "Takip ettiğiniz uzman artık yeni danışmanlık kabul ediyor."
    assert _web_push_copy("TOTALLY_UNKNOWN") == "Dental AI'da yeni bir bildiriminiz var."


def _registration_db(monkeypatch, tmp_path):
    engine = create_engine(
        "sqlite:///" + str(tmp_path / "v96-fcm-registration.db"),
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(mobile_api, "engine", engine)
    now = main._utcnow_naive()
    token = "v96-fcm-owner-session"
    with Session(engine, expire_on_commit=False) as session:
        owner = main.User(username="v96-fcm-owner", role="DOCTOR", display_name="Owner", email_verified_at=now)
        session.add(owner)
        session.commit()
        session.add(main.SessionToken(token_hash=main.hash_session_token(token), user_id=owner.id, expires_at=now + timedelta(days=1)))
        session.commit()
        owner_id = owner.id
    return engine, owner_id, token


@pytest.mark.skipif(TestClient is None, reason="Starlette TestClient unavailable")
def test_registration_stores_raw_android_token_for_direct_fcm(monkeypatch, tmp_path):
    engine, owner_id, token = _registration_db(monkeypatch, tmp_path)
    device_id = str(uuid.uuid4())
    headers = {"Authorization": "Bearer " + token}

    with TestClient(main.app) as client:
        registered = client.post(
            "/api/mobile/v1/push/devices",
            headers=headers,
            json={
                "device_id": device_id,
                "expo_push_token": "ExpoPushToken[abcdefgh12345678]",
                "platform": "android",
                "installation_proof": "a" * 64,
                "device_push_token": FAKE_FCM_TOKEN,
            },
        )
        assert registered.status_code == 200
        assert registered.json()["delivery_enabled"] is True

    with Session(engine) as session:
        row = session.exec(select(main.MobilePushDevice).where(main.MobilePushDevice.device_id == device_id)).one()
        assert row.user_id == owner_id
        assert row.fcm_device_token == FAKE_FCM_TOKEN
        assert row.expo_push_token == "ExpoPushToken[abcdefgh12345678]"


@pytest.mark.skipif(TestClient is None, reason="Starlette TestClient unavailable")
def test_registration_rejects_malformed_and_ios_raw_tokens(monkeypatch, tmp_path):
    engine, owner_id, token = _registration_db(monkeypatch, tmp_path)
    headers = {"Authorization": "Bearer " + token}

    with TestClient(main.app) as client:
        malformed = client.post(
            "/api/mobile/v1/push/devices",
            headers=headers,
            json={"device_id": str(uuid.uuid4()), "expo_push_token": "ExpoPushToken[abcdefgh12345678]", "platform": "android", "installation_proof": "a" * 64, "device_push_token": "has space!"},
        )
        assert malformed.status_code == 422
        ios_raw = client.post(
            "/api/mobile/v1/push/devices",
            headers=headers,
            json={"device_id": str(uuid.uuid4()), "expo_push_token": "ExpoPushToken[abcdefgh12345678]", "platform": "ios", "installation_proof": "a" * 64, "device_push_token": FAKE_FCM_TOKEN},
        )
        assert ios_raw.status_code == 422
        legacy = client.post(
            "/api/mobile/v1/push/devices",
            headers=headers,
            json={"device_id": str(uuid.uuid4()), "expo_push_token": "ExpoPushToken[abcdefgh12345678]", "platform": "android", "installation_proof": "a" * 64},
        )
        assert legacy.status_code == 200


def _receipts_db(tmp_path):
    engine = create_engine(
        "sqlite:///" + str(tmp_path / "v96-fcm-receipts.db"),
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(engine)
    now = main._utcnow_naive()
    with Session(engine, expire_on_commit=False) as session:
        user = main.User(username="v96-fcm-owner", role="DOCTOR", display_name="Owner")
        session.add(user)
        session.commit()
        device = main.MobilePushDevice(
            user_id=user.id,
            device_id=str(uuid.uuid4()),
            expo_push_token="ExpoPushToken[abcdefgh12345678]",
            fcm_device_token=FAKE_FCM_TOKEN,
            platform="android",
            enabled=True,
        )
        session.add(device)
        session.commit()
        session.refresh(device)
        return engine, user.id, device.device_id, device


def test_reservation_picks_direct_fcm_only_when_configured(monkeypatch, tmp_path, account):
    engine, user_id, device_id, device = _receipts_db(tmp_path)

    reserved = reserve_mobile_push_deliveries(engine, event_id=61, user_id=user_id, devices=[device])
    assert len(reserved) == 1
    assert reserved[0]["transport"] == "fcm"
    assert reserved[0]["token"] == FAKE_FCM_TOKEN
    with Session(engine) as session:
        row = session.get(main.MobilePushDelivery, reserved[0]["id"])
        assert row.transport == "fcm"

    monkeypatch.delenv("FCM_SERVICE_ACCOUNT_JSON", raising=False)
    replay = reserve_mobile_push_deliveries(engine, event_id=62, user_id=user_id, devices=[device])
    assert len(replay) == 1
    assert replay[0]["transport"] == "expo"
    assert replay[0]["token"] == "ExpoPushToken[abcdefgh12345678]"


def test_direct_fcm_delivery_completes_as_delivered_without_receipt_polling(tmp_path, account):
    engine, user_id, device_id, device = _receipts_db(tmp_path)
    reserved = reserve_mobile_push_deliveries(engine, event_id=63, user_id=user_id, devices=[device])

    completed = complete_mobile_push_deliveries(engine, reserved, {
        "enabled": True, "sent": 1,
        "tickets": [{"token_fingerprint": token_fingerprint(FAKE_FCM_TOKEN), "status": "ok", "ticket_id": None, "error_code": None}],
        "errors": [],
    })
    assert completed == 1
    with Session(engine) as session:
        row = session.get(main.MobilePushDelivery, reserved[0]["id"])
        assert row.status == "DELIVERED"
        assert row.ticket_id is None
    assert poll_due_mobile_push_receipts(engine) == 0


def test_direct_fcm_dead_token_retires_device_by_transport_fingerprint(tmp_path, account):
    engine, user_id, device_id, device = _receipts_db(tmp_path)
    reserved = reserve_mobile_push_deliveries(engine, event_id=64, user_id=user_id, devices=[device])

    completed = complete_mobile_push_deliveries(engine, reserved, {
        "enabled": True, "sent": 0,
        "tickets": [{"token_fingerprint": token_fingerprint(FAKE_FCM_TOKEN), "status": "error", "ticket_id": None, "error_code": "DeviceNotRegistered"}],
        "errors": [],
    })
    assert completed == 1
    with Session(engine) as session:
        row = session.get(main.MobilePushDelivery, reserved[0]["id"])
        assert row.status == "DEVICE_NOT_REGISTERED"
        device_row = session.exec(select(main.MobilePushDevice).where(main.MobilePushDevice.device_id == device_id)).one()
        assert device_row.enabled is False


# ---------------------------------------------------------------------------
# V97: kullanıcı JSON'u hangi ortam adıyla eklediyse bulunsun + platformların
# satır sonu saklaması onarılır ('jsonu env'e ekledim deploy ettim' — isim
# uyumsuzluğu bildirim gelmemesinin olası köklerindendi).
# ---------------------------------------------------------------------------
def test_v97_discovers_alternative_env_names(monkeypatch, tmp_path, account):
    from app import mobile_fcm

    for name in (
        "FIREBASE_SERVICE_ACCOUNT",
        "FIREBASE_ADMIN_SDK_JSON",
        "FIREBASE_ADMIN_JSON",
        "FIREBASE_CREDENTIALS_JSON",
        "GOOGLE_CREDENTIALS_JSON",
        "GOOGLE_APPLICATION_CREDENTIALS_JSON",
    ):
        for stale in mobile_fcm.ENV_NAMES:
            monkeypatch.delenv(stale, raising=False)
        monkeypatch.setenv(name, json.dumps(account))
        assert mobile_fcm.is_configured() is True, name


def test_v97_discovers_service_account_from_file_path(monkeypatch, tmp_path, account):
    from app import mobile_fcm

    for name in mobile_fcm.ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    path = tmp_path / "service-account.json"
    path.write_text(json.dumps(account), encoding="utf-8")
    monkeypatch.setenv("FIREBASE_SERVICE_ACCOUNT_FILE", str(path))
    assert mobile_fcm.is_configured() is True


def test_v97_repairs_literal_newline_escapes_in_private_key(monkeypatch, account):
    from app import mobile_fcm

    escaped = dict(account)
    escaped["private_key"] = account["private_key"].replace("\n", "\\n")
    for name in mobile_fcm.ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("FIREBASE_SERVICE_ACCOUNT", json.dumps(escaped))
    loaded = mobile_fcm._load_service_account()
    assert "PRIVATE KEY" in loaded["private_key"]
    assert "\n" in loaded["private_key"], "RS256 imzası gerçek satır sonu ister"
