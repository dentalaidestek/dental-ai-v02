"""Foto Fikir şema uyumluluğu: Render'da init_db() çalışmadığı için
fotofikirjob tablosu require_schema uyumluluk yolundan kurulmalıdır.
Aynı tablo mobil push yardımcılarının kalıbıyla test edilir."""

from sqlalchemy import inspect
from sqlmodel import Session, create_engine

from app.migrate import _ensure_foto_fikir_job_table

EXPECTED_COLUMNS = {
    "id", "user_id", "kind", "topic", "style_id", "payload",
    "image_path", "status", "provider", "model", "created_at",
}
EXPECTED_INDEXES = {"ix_fotofikirjob_user_id", "ix_fotofikirjob_kind", "ix_fotofikirjob_created_at"}


def test_ensure_foto_fikir_job_table_creates_table_and_indexes(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/ff.db")
    _ensure_foto_fikir_job_table(engine)
    inspector = inspect(engine)
    assert inspector.has_table("fotofikirjob")
    columns = {column["name"] for column in inspector.get_columns("fotofikirjob")}
    assert EXPECTED_COLUMNS <= columns
    index_names = {index["name"] for index in inspector.get_indexes("fotofikirjob")}
    assert EXPECTED_INDEXES <= index_names


def test_ensure_foto_fikir_job_table_is_idempotent_and_writable(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/ff.db")
    _ensure_foto_fikir_job_table(engine)
    # Render her açılışta require_schema ile bu yardımcıyı çağırır; ikinci
    # çağrı hata vermemeli (checkfirst=true idempotentlik sözleşmesi).
    _ensure_foto_fikir_job_table(engine)
    from app.foto_fikir_api import FotoFikirJob

    with Session(engine) as session:
        session.add(FotoFikirJob(
            id="j1", user_id=7, kind="IMAGE",
            payload='{"image_paths":["/uploads/foto_fikir/a.png"]}',
        ))
        session.commit()
        assert session.get(FotoFikirJob, "j1") is not None
