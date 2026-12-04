"""E-posta gönderim hatasının gerçek nedeni yüzeye çıkmalı.

Kullanıcı "e-posta gönderilemedi" ile karşılaştığında jenerik mesaj yetmez:
Brevo'nun gerçek hatası (geçersiz anahtar, günlük kota, doğrulanmamış
gönderen) ekran metninde görünür ki yönetici kaynağı loglara bakmadan bulsun.
"""
import urllib.error

import pytest

from app.main import email_send_error_detail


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


def test_runtime_error_and_urLError_passthrough():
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


def test_login_swallow_points_wire_the_detail():
    """Mobil + web giriş akışlarındaki 503'ler ayrıntıyı taşımak zorunda."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    mobile_api = (root / "app" / "mobile_api.py").read_text(encoding="utf-8")
    main_api = (root / "app" / "main.py").read_text(encoding="utf-8")
    account_api = (root / "app" / "mobile_account_api.py").read_text(encoding="utf-8")

    # Mobil login: hem e-posta doğrulaması hem yeni cihaz kodu ayrıntı taşır.
    assert "Doğrulama e-postası gönderilemedi (' + email_send_error_detail(exc)" in mobile_api
    assert 'Doğrulama kodu gönderilemedi (" + email_send_error_detail(exc)' in mobile_api
    # Web login (şablon hata metni) + uzman cihaz kontrolü + admin kapısı.
    assert '"Doğrulama e-postası gönderilemedi (" + email_send_error_detail(exc)' in main_api
    assert '"Doğrulama kodu gönderilemedi (" + email_send_error_detail(exc)' in main_api
    assert '":Doğrulama kodu gönderilemedi ("' not in main_api  # yutma noktası kalıntısı yok
    assert "email_send_error_detail(exc)+\")" in main_api or "email_send_error_detail(exc) + \")" in main_api
    assert "web.email_send_error_detail(exc)" in account_api
    # Yeni cihaz akışının kendisi vardır: şifre doğruysa e-postaya 6 haneli kod gider.
    assert "_create_device_challenge" in main_api and "_create_device_challenge" in mobile_api
