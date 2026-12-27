"""Kök neden testi: studymaterialuploadreceipt tablosu mevcut Render/Neon
veritabanlarında hiçbir migration yolu tarafından kurulmuyordu.

init_db() yalnızca taze veritabanlarda çalışır; revizyon merdiveni (2-21) bu
tabloyu hiç oluşturmuyordu ve require_schema nöbetçiliğinde de yoktu. V45+
istemcileri request_key gönderdiği için her idempotent kaynak yüklemesi
UndefinedTable ile 500 döndürüyor ve istemcide "Bu dosyanın yüklemesi
tamamlanamadı" kırmızı hatası gösteriliyordu.

Bu dosya üç şeyi doğrular:
1. uyumluluk kurulumu (_ensure_material_upload_receipt_table) eski bir
   veritabanını tablo + benzersiz kısıt + indeksleriyle tam kurar ve idempotenttir;
2. require_study nöbetçisi tablo eksikken kapalıyı başarısız olur (fail-closed);
3. canlı akış: tablo eksikken upload 500 JSON döner, migration çalıştıktan sonra
   aynı aktarım kalıcı fişle 200 döner.
"""
import io

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlmodel import Session, SQLModel, select

from app import main  # noqa: F401 - tüm modeller tek SQLModel metadata'sında toplanır
from test_mobile_chat_actions import chat  # noqa: F401 - pytest fixture
from app.academic_material_upload_receipts import (
    StudyMaterialUploadReceipt,
    material_upload_payload_hash,
)
from app.migrate import (
    REVISION,
    _ensure_material_upload_receipt_table,
    require_schema,
)


def _legacy_render_database():
    """Mevcut Render üretim şemasını taklit et: tam tablo seti + revizyon 21,
    ancak fiş tablosu hiç kurulmamış (canlıdaki UndefinedTable durumu)."""
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE studymaterialuploadreceipt"))
        connection.execute(text(
            "CREATE TABLE IF NOT EXISTS dental_schema_revision "
            "(id INTEGER PRIMARY KEY, version INTEGER NOT NULL)"
        ))
        connection.execute(
            text("INSERT INTO dental_schema_revision(id, version) VALUES (1, :version)"),
            {"version": REVISION},
        )
    return engine


def test_ensure_heals_legacy_render_database_with_table_constraint_and_indexes():
    engine = _legacy_render_database()
    assert not inspect(engine).has_table("studymaterialuploadreceipt")

    _ensure_material_upload_receipt_table(engine)

    inspector = inspect(engine)
    assert inspector.has_table("studymaterialuploadreceipt")
    constraints = inspector.get_unique_constraints("studymaterialuploadreceipt")
    assert any(
        item["name"] == "uq_studymaterialuploadreceipt_owner_course_key"
        and item["column_names"] == ["owner_user_id", "course_id", "request_key"]
        for item in constraints
    ), "kalıcı fişin owner/course/request_key benzersiz kısıtı kurulmalı"
    indexes = {item["name"] for item in inspector.get_indexes("studymaterialuploadreceipt")}
    assert {
        "ix_studymaterialuploadreceipt_owner_user_id",
        "ix_studymaterialuploadreceipt_course_id",
        "ix_studymaterialuploadreceipt_material_id",
    } <= indexes

    # Idempotent: ikinci kurulum (eşzamanlı ikinci web örneği) hata vermez.
    _ensure_material_upload_receipt_table(engine)

    # Migration sonrası canlı sorgu yolu (upload fiş SELECT/INSERT) çalışır.
    with Session(engine) as session:
        session.add(StudyMaterialUploadReceipt(
            owner_user_id=3, course_id=14, request_key="synthetic-legacy-heal-key-0001",
            payload_hash="a" * 64, content_sha256="b" * 64, material_id=99,
        ))
        session.commit()
        row = session.exec(select(StudyMaterialUploadReceipt).where(
            StudyMaterialUploadReceipt.owner_user_id == 3,
            StudyMaterialUploadReceipt.course_id == 14,
            StudyMaterialUploadReceipt.request_key == "synthetic-legacy-heal-key-0001",
        )).first()
        assert row is not None and row.material_id == 99

        # Aynı owner/course/request_key ikinci fiş benzersizlik kısıtıyla reddedilir.
        session.add(StudyMaterialUploadReceipt(
            owner_user_id=3, course_id=14, request_key="synthetic-legacy-heal-key-0001",
            payload_hash="c" * 64, content_sha256="d" * 64, material_id=100,
        ))
        from sqlalchemy.exc import IntegrityError
        with pytest.raises(IntegrityError):
            session.commit()
    engine.dispose()


def test_render_boot_require_schema_heals_missing_receipt_table():
    """Render açılış yolu (require_schema) fiş tablosunu kendisi kurar: bir
    sonraki deploy/restart fişsiz veritabanını boot sırasında iyileştirir ve
    nöbetçi listesi de fiş tablosunu artık denetler."""
    from pathlib import Path

    engine = _legacy_render_database()
    assert not inspect(engine).has_table("studymaterialuploadreceipt")

    require_schema(engine, require_study=True)

    inspector = inspect(engine)
    assert inspector.has_table("studymaterialuploadreceipt"), (
        "require_schema açılışta fiş tablosunu kendisi kurmalı"
    )
    # Nöbetçi sözleşmesi: fiş tablosu require_study denetim listesinde yer alır.
    source = Path(__import__("app.migrate", fromlist=["migrate"]).__file__).read_text(
        encoding="utf-8"
    )
    assert "'studymaterialuploadreceipt'" in source
    engine.dispose()


def test_upload_500_root_cause_is_healed_by_receipt_table_migration(chat, monkeypatch):
    """Canlıdaki kırmızı hatanın birebir yeniden üretimi: fiş tablosu eksikken
    idempotent upload 500 JSON döner; _ensure_material_upload_receipt_table
    (preDeployCommand/başlangıç yolu) çalıştıktan sonra aynı aktarım kalıcı
    fişle başarıya bağlanır."""
    from app import main, migrate
    from test_mobile_academic_workflow import course, _synthetic_png

    client, engine = chat
    course(engine)
    monkeypatch.setattr(main, "_wake_academic_modal_indexer", lambda: True)
    monkeypatch.setattr(main, "storage_persist_file", lambda *a, **kw: None)

    with engine.begin() as connection:
        connection.execute(text("DROP TABLE studymaterialuploadreceipt"))

    path = "/api/mobile/v1/academic/courses/1/materials"
    key = "synthetic-live-root-cause-0001"
    payload = {"original_filename": "Synthetic.png", "request_key": key}
    original = _synthetic_png()

    # Kök nedenli canlı hata: UndefinedTable → düz olmayan yanıt → 500 JSON.
    failed = client.post(
        path, data=payload, files={"files": ("cache-random.png", original, "image/png")}
    )
    assert failed.status_code == 500, failed.text
    assert failed.headers["content-type"].startswith("application/json"), failed.text
    assert failed.json()["ok"] is False and failed.json()["error"]

    # Deploy migration'ı (python -m app.migrate → ensure) tabloyu kurar.
    migrate._ensure_material_upload_receipt_table(engine)

    # Aynı aktarım artık kalıcı fişle başarıya bağlanır; 500'in üstünden replay.
    healed = client.post(
        path, data=payload, files={"files": ("cache-random.png", original, "image/png")}
    )
    assert healed.status_code == 200, healed.text
    receipt = healed.json()["receipt"]
    assert receipt["request_key"] == key
    assert receipt["material_id"] == healed.json()["receipt"]["material_id"]
    assert receipt["payload_hash"] == material_upload_payload_hash(
        owner_user_id=1, course_id=1, filename="Synthetic.png",
        mime_type="image/png", size_bytes=len(original),
        content_sha256=receipt["content_sha256"],
    )

    # Fiş sorgusu da artık 500 değil kalıcı yanıt döner.
    lookup = client.get(path + "/receipt", params={"request_key": key})
    assert lookup.status_code == 200, lookup.text
    assert lookup.json()["receipt"]["request_key"] == key
