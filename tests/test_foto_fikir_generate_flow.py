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
