"""E-posta gönderim hatası: gerçek neden logda, ekranda Türkçe.

Kullanıcı ham backend metni (psycopg2, İngilizce sağlayıcı gövdeleri)
görmez; kategoriye göre dürüst Türkçe cümle + kısa kod ekrana gider,
teknik ayrıntı yalnızca Render loglarına yazılır. Ayrıca prod'un
init_db'siz startup yolu (Render) expertdevicechallenge sütunlarını
garanti etmelidir: yeni cihaz girişi UndefinedColumn ile ölümdür.
"""
import re
import urllib.error

import pytest
from sqlalchemy import create_engine, inspect, text

from app.main import email_send_error_detail, turkish_email_send_error


class _FakeHTTPError(urllib.error.HTTPError):
    def __init__(self, code: int, body: bytes):
        super().__init__("https://api.brevo.com/v3/smtp/email", code, "error", {}, None)
        self._body = body

    def read(self, *args, **kwargs) -> bytes:
        return self._body


def test_http_error_carries_status_and_body():
    detail = email_send_error_detail(_FakeHTTPError(401, b'{"message":"Invalid API key"}'))
    assert detail.startswith("Brevo HTTP 401:")
    assert "Invalid API key" in detail


def test_unreadable_body_falls_back_to_status():
    class _Broken(_FakeHTTPError):
        def read(self, *args, **kwargs) -> bytes:
            raise OSError("body gone")

    detail = email_send_error_detail(_Broken(429, b""))
    assert detail == "Brevo HTTP 429: gövde yok"


def test_runtime_error_and_urlerror_passthrough():
    assert email_send_error_detail(RuntimeError("BREVO_API_KEY tanımlı değil.")) == "BREVO_API_KEY tanımlı değil."
    detail = email_send_error_detail(urllib.error.URLError("temporary failure in name resolution"))
    assert "temporary failure" in detail


def test_long_and_multiline_bodies_are_truncated_and_flattened():
    body = ("x" * 500).encode("utf-8")
    detail = email_send_error_detail(_FakeHTTPError(400, body))
    assert len(detail) <= 220 + len("Brevo HTTP 400: ")
    detail2 = email_send_error_detail(_FakeHTTPError(400, b"line1\nline2"))
    assert "\n" not in detail2
    assert "line1 line2" in detail2


def test_turkish_mapping_covers_every_category():
    cases = [
        (RuntimeError("(psycopg2.errors.UndefinedColumn) column expertdevicechallenge.public_token does not exist"), "DB-SCHEMA", "veritabanı güncelleniyor"),
        (RuntimeError("BREVO_API_KEY tanımlı değil."), "MAIL-CONFIG", "yapılandırılmamış"),
        (_FakeHTTPError(401, b'{"message":"Invalid API key"}'), "MAIL-AUTH", "anahtarı geçersiz"),
        (_FakeHTTPError(403, b'{"message":"Sender not verified"}'), "MAIL-AUTH", "anahtarı geçersiz"),
        (_FakeHTTPError(429, b'{"message":"Daily quota exceeded"}'), "MAIL-QUOTA", "günlük sınırına ulaştı"),
        (_FakeHTTPError(400, b'{"message":"Invalid sender"}'), "MAIL-SEND", "isteği reddetti"),
        (urllib.error.URLError("temporary failure in name resolution"), "MAIL-NET", "ulaşılamadı"),
        (RuntimeError("bilmecelik bir şey"), "MAIL-ERR", "şu anda yanıt vermiyor"),
    ]
    for exc, code, fragment in cases:
        shown = turkish_email_send_error(exc)
        assert shown.endswith(f"(Kod: {code})"), shown
        assert fragment in shown, shown


def test_turkish_message_leaks_no_english_jargon():
    """Ham gövde/İngilizce teknik metin ekrana sızmaz; sadece logda."""
    shown = turkish_email_send_error(RuntimeError("(psycopg2.errors.UndefinedColumn) column expertdevicechallenge.public_token does not exist LINE 1: ..."))
    assert "psycopg2" not in shown
    assert "does not exist" not in shown
    assert "LINE 1" not in shown
    shown2 = turkish_email_send_error(_FakeHTTPError(401, b'{"message":"Invalid API key"}'))
    assert "Invalid API key" not in shown2


def test_expert_device_challenge_columns_are_added_idempotently(tmp_path):
    """Render'da init_db koşmadığı için baseline'da olmayan sütunlar
    migrate.require_schema içinde garanti edilir: eksik sütunlar eklenir,
    ikinci koşum değişiklik yapmadan geçer."""
    from app.migrate import _ensure_expert_device_challenge_columns

    engine = create_engine("sqlite:///" + str(tmp_path / "schema.db"))
    # Prod'daki eski tablo: public_token/device_name/platform/public_key yok.
    with engine.begin() as connection:
        connection.execute(text(
            'CREATE TABLE expertdevicechallenge ('
            'id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, device_key_hash VARCHAR NOT NULL, '
            'code_hash VARCHAR NOT NULL, expires_at DATETIME NOT NULL, attempts INTEGER, used_at DATETIME)'
        ))
    _ensure_expert_device_challenge_columns(engine)
    columns = {column["name"] for column in inspect(engine).get_columns("expertdevicechallenge")}
    assert {"public_token", "device_name", "platform", "public_key", "created_at", "attempts"} <= columns
    indexes = {item["name"] for item in inspect(engine).get_indexes("expertdevicechallenge")}
    assert "ix_expertdevicechallenge_public_token" in indexes
    # İkinci koşum idempotent: hata vermez, sütunlar durur.
    _ensure_expert_device_challenge_columns(engine)
    columns_again = {column["name"] for column in inspect(engine).get_columns("expertdevicechallenge")}
    assert columns_again == columns


def test_missing_table_is_a_noop(tmp_path):
    """Tablo hiç yoksa (fresh DB) helper sessizce geçer; create_all/baseline kurar."""
    from app.migrate import _ensure_expert_device_challenge_columns

    engine = create_engine("sqlite:///" + str(tmp_path / "empty.db"))
    _ensure_expert_device_challenge_columns(engine)  # tablo yok → noop, hata yok


def test_require_schema_runs_the_device_challenge_ensure():
    """Prod startup'ı require_schema'dan geçer; ensure çağrısı zorunludur."""
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "app" / "migrate.py").read_text(encoding="utf-8")
    assert "def _ensure_expert_device_challenge_columns" in source
    require_body = source[source.index("def require_schema"):source.index("def _create_study_tables")]
    assert "_ensure_expert_device_challenge_columns(engine)" in require_body


def test_login_swallow_points_wire_the_turkish_detail():
    """Mobil + web giriş akışlarındaki 503'ler Türkçe eşlemeyi kullanmak zorunda."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    mobile_api = (root / "app" / "mobile_api.py").read_text(encoding="utf-8")
    main_api = (root / "app" / "main.py").read_text(encoding="utf-8")
    account_api = (root / "app" / "mobile_account_api.py").read_text(encoding="utf-8")

    assert len(re.findall(r"turkish_email_send_error\(exc\)", mobile_api)) >= 2, "both mobile login 503 paths use the Turkish mapping"
    assert "email_send_error_detail(exc)" not in mobile_api, "mobil login artık ham ayrıntıyı ekrana basmaz"
    assert main_api.count("turkish_email_send_error(exc)") >= 5, "web login (2), device/check, admin kapısı, e-posta değişimi"
    assert 'email_send_error_detail(exc) + ")"' not in main_api and 'email_send_error_detail(exc)+")' not in main_api
    assert "web.turkish_email_send_error(exc)" in account_api
    # Yeni cihaz akışının kendisi vardır: şifre doğruysa e-postaya 6 haneli kod gider.
    assert "_create_device_challenge" in main_api and "_create_device_challenge" in mobile_api
