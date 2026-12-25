"""V82: canlı 500 kök nedeni repro — sosyalcomment tablosu kolon-yoksun
senaryosunda comment_rows'un gerçekten kırılıp kırılmadığını kanıtlar.

Canlıda olan: modelde reply_to_user_id VAR ama Postgres tablosunda YOK
(migrate kolon ALTER'ı ilerlememiş). SQLAlchemy SELECT reply_to_user_id
üretir → ProgrammingError → 500 "Sunucu geçici bir sorun yaşadı".

Bu repro sqlite'ta elle tablodan kolonu DÜŞÜRÜP aynı hatayı üretir.
"""
import uuid
from datetime import datetime, timedelta, timezone


from sqlmodel import Session, create_engine, select

from app import main
from app.expert_social_models import SocialComment, SocialPost  # noqa: F401


def run():
    engine = create_engine("sqlite:///tmp_v82_repro.db", connect_args={"check_same_thread": False})
    from sqlmodel import SQLModel
    SQLModel.metadata.create_all(engine)
    # register() main.engine'e bakar — repro motoruna bağla (test_api deseni).
    main.engine = engine
    from fastapi import FastAPI
    from app.expert_social_api import register
    app = FastAPI()
    register(app, main)
    from fastapi.testclient import TestClient
    c = TestClient(app)
    c.cookies.set(main.SESSION_COOKIE, "t1")
    c.headers.update({"Origin": "http://testserver", "X-Dental-Social": "1"})

    with Session(engine) as s:
        now = datetime.now(timezone.utc)
        s.add(main.User(id=1, username="u1", role="DOCTOR", display_name="Üye 1",
                        email=None, email_verified_at=now))
        s.add(main.SessionToken(token_hash=main.hash_session_token("t1"), user_id=1,
                                expires_at=now + timedelta(days=1)))
        s.add(main.ExpertProfile(
            user_id=1, specialty="Ortodonti",
            application_status="APPROVED", verification_status="VERIFIED",
            specialty_verified=True, credential_document_path="x.pdf",
            phone="05300000000", availability="AVAILABLE",
        ))
        s.commit()
        post = c.post("/api/expert-social/posts", json={
            "text": "V82 repro gönderisi", "idempotency_key": str(uuid.uuid4())})
        assert post.status_code == 200, post.text
        post_id = post.json()["id"]

    print("1) Normal akış (kolon VAR):")
    r = c.get(f"/api/expert-social/posts/{post_id}/comments")
    print("   GET comments →", r.status_code)

    # Kolonu DÜŞÜR — canlı Postgres'in migrate edilmemiş hali.
    # SQLite FK tanımı kolona atıfta kalır; tabloyu yeniden kur (Postgres'te
    # DROP COLUMN sorunsuz — burada repro için tabloyu kolonsuz rebuild):
    with engine.connect() as conn:
        conn.exec_driver_sql("DROP TABLE socialcomment")
        conn.exec_driver_sql("""
            CREATE TABLE socialcomment (
                id INTEGER PRIMARY KEY,
                post_id INTEGER NOT NULL,
                author_id INTEGER NOT NULL,
                parent_id INTEGER,
                text TEXT NOT NULL,
                status VARCHAR NOT NULL,
                reasons_json VARCHAR NOT NULL,
                idempotency_key VARCHAR NOT NULL,
                version INTEGER NOT NULL,
                created_at TIMESTAMP NOT NULL,
                updated_at TIMESTAMP NOT NULL,
                UNIQUE (author_id, idempotency_key)
            )
        """)
        conn.commit()
    print("2) Kolon DÜŞÜRÜLDÜ (canlı senaryo):")

    r2 = c.get(f"/api/expert-social/posts/{post_id}/comments")
    print("   GET comments →", r2.status_code, r2.text[:140])
    return r2.status_code == 500


if __name__ == "__main__":
    import os
    if os.path.exists("tmp_v82_repro.db"):
        os.remove("tmp_v82_repro.db")
    broke = run()
    print("\nSONUÇ:", "500 ÜRETİLDİ — kök neden KANITLANDI" if broke else "beklenmedik")
