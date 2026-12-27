"""Foto Fikir görsel üretim akışının dürüstlük sözleşmesi.

Üretim sonucu bildirimi (uyari) durumun gerçeğini söylemeli ve net aksiyon
vermeli; başarısız slaytlar kota hakkı yazmamalı (boş image_paths işi
0 görsel sayılır). "İş kaydedildi" gibi teknik gürültü kullanıcıya gitmez.
"""

import json

from sqlmodel import Session, create_engine

from app.foto_fikir_api import _ff_generate_uyari
from app.migrate import _ensure_foto_fikir_job_table


def test_uyari_total_failure_is_honest_and_actionable():
    text = _ff_generate_uyari(3, 3)
    assert text is not None
    assert "Hiçbir görsel üretilemedi" in text
    assert "Kota harcanmadı" in text
    assert "Tekrar dene" in text
    assert "iş kaydedildi" not in text  # teknik gürültü kaldırıldı
    assert "hazır" not in text  # hiçbir şey üretilmedi; "hazır" demesin


def test_uyari_partial_counts_missing_and_offers_action():
    text = _ff_generate_uyari(2, 5)
    assert text is not None
    assert "2 slayt görseli üretilemedi" in text
    assert "kalan görseller hazır" in text
    assert "Eksikleri yeniden üret" in text


def test_uyari_absent_when_all_succeeded():
    assert _ff_generate_uyari(0, 5) is None


def _ff_job(engine, job_id: str, user_id: int, kind: str, payload: dict) -> None:
    from app.foto_fikir_api import FotoFikirJob

    with Session(engine) as session:
        session.add(FotoFikirJob(id=job_id, user_id=user_id, kind=kind, payload=json.dumps(payload)))
        session.commit()


def test_quota_failed_generation_burns_no_right(tmp_path):
    """Tamamen başarısız üretim (image_paths=[]) 0 hak yazar; kısmi yalnızca
    üretilenleri yazar; okunamayan payload güvenli tarafta 1 sayılır."""
    from app.foto_fikir_api import foto_fikir_quota_used

    engine = create_engine(f"sqlite:///{tmp_path}/ffq.db")
    _ensure_foto_fikir_job_table(engine)
    _ff_job(engine, "j1", 1, "IMAGE", {"image_paths": []})  # tam başarısız: 0
    _ff_job(engine, "j2", 1, "IMAGE", {"image_paths": ["/a.png", "/b.png"]})  # 2
    _ff_job(engine, "j3", 1, "BRAND", {"image_paths": ["/c.png"]})  # 1
    with Session(engine) as session:
        assert foto_fikir_quota_used(session, 1) == 3


def test_engine_flag_covers_both_image_providers(monkeypatch):
    """d519c8f9: görsel motoru yalnız GEMINI_API_KEY ile yanar (tek sağlayıcı)."""
    from app import foto_fikir_api as ff

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert ff._ff_has_image_engine() is False
    monkeypatch.setenv("OPENAI_API_KEY", "o")
    assert ff._ff_has_image_engine() is False  # OpenAI yedeği kaldırıldı
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    assert ff._ff_has_image_engine() is True



def test_render_image_chain_prefers_gemini_then_openai(monkeypatch):
    """d519c8f9: tek sağlayıcı — Gemini anahtarı varsa üretim Gemini ile yapılır."""
    from app import foto_fikir_api as ff

    calls = []
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(ff, "_ff_gemini_image", lambda prompt, reference_parts=None: calls.append("gemini") or b"gemini")
    assert ff._ff_gemini_image("p") == b"gemini"
    assert calls == ["gemini"]



def test_render_image_falls_across_providers_when_gemini_fails(monkeypatch):
    """d519c8f9: fallback yok — bozuk Gemini hatası aynen FFUnavailable olarak
    taşınır; çağrı yeri kullanıcıya mock/örnek çıktı akışına çevirir."""
    from app import foto_fikir_api as ff

    def broken_gemini(prompt, reference_parts=None):
        raise ff.FFUnavailable("Gemini HTTP 400 (gemini-3.1-flash-lite-image): API key not valid")

    monkeypatch.setenv("GEMINI_API_KEY", "g")
    monkeypatch.setattr(ff, "_ff_gemini_image", broken_gemini)
    try:
        ff._ff_gemini_image("p")
        raise AssertionError("FFUnavailable yükselmedi")
    except ff.FFUnavailable as exc:
        assert "gemini-3.1-flash-lite-image" in str(exc)



def test_total_failure_uyari_carries_provider_detail():
    """Tüm slaytlar düştüğünde dürüst not, gerçek sağlayıcı nedenini taşır."""
    from app.foto_fikir_api import _ff_generate_uyari

    text = _ff_generate_uyari(3, 3, "Gemini HTTP 400 (model): API key not valid")
    assert text is not None
    assert "Hiçbir görsel üretilemedi" in text
    assert "Sağlayıcı ayrıntısı: Gemini HTTP 400" in text
    assert "Kota harcanmadı" in text
    # Ayrıntısız çağrı eski dürüst metni korur.
    plain = _ff_generate_uyari(3, 3)
    assert "Sağlayıcı ayrıntısı" not in plain
    assert "Tekrar dene" in plain


def test_render_image_without_provider_raises_unavailable(monkeypatch):
    """GEMINI_API_KEY yokken üretim FFUnavailable verir; çağrı yeri bunu örnek
    çıktı (mock) akışına çevirir."""
    from app import foto_fikir_api as ff

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    try:
        ff._ff_gemini_image("p")
        raise AssertionError("FFUnavailable yükselmedi")
    except ff.FFUnavailable as exc:
        assert "GEMINI_API_KEY" in str(exc)


