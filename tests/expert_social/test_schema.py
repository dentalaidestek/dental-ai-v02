import pytest
from sqlalchemy import text, inspect
from sqlmodel import create_engine
from app import main
from app.expert_social_schema import apply, require_schema
from app.expert_social_models import SOCIAL_MODELS


def test_schema_idempotent_and_readiness_rejects_missing_table(tmp_path):
    engine = create_engine("sqlite:///" + str(tmp_path / "migration.db"))
    main.User.__table__.create(engine)
    with pytest.raises(RuntimeError):
        require_schema(engine)
    apply(engine)
    apply(engine)
    require_schema(engine)
    assert all(inspect(engine).has_table(m.__tablename__) for m in SOCIAL_MODELS)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE socialcomment"))
    with pytest.raises(RuntimeError):
        require_schema(engine)


def test_social_revision_one_upgrades_to_three_without_losing_posts(tmp_path):
    from app.expert_social_models import SocialFollow, SocialPost

    engine = create_engine("sqlite:///" + str(tmp_path / "upgrade.db"))
    main.User.__table__.create(engine)
    apply(engine)
    with engine.begin() as conn:
        conn.execute(text("UPDATE dental_social_revision SET version=1"))
        SocialFollow.__table__.drop(conn)
    with pytest.raises(RuntimeError):
        require_schema(engine)
    apply(engine)
    require_schema(engine)
    with engine.connect() as conn:
        # V90'tan beri SCHEMA_VERSION=4 (Instagram tarzı bildirim dedup şeması);
        # eski sürümler apply() ile EN GÜNCEL revizyona yükselir.
        from app.expert_social_schema import SCHEMA_VERSION
        assert (
            conn.execute(text("SELECT version FROM dental_social_revision")).scalar()
            == SCHEMA_VERSION
        )
    assert inspect(engine).has_table(SocialPost.__tablename__)


def test_upgrade_existing_social_tables_creates_queue_and_expiry_indexes(tmp_path):
    expected = {
        "socialpost": "ix_socialpost_moderation",
        "socialcomment": "ix_socialcomment_moderation",
        "publication": "ix_publication_moderation",
        "doimatch": "ix_doimatch_created_at",
        "socialadminstepupchallenge": "ix_socialadminstepupchallenge_user_expiry",
        "socialadminstepupsession": "ix_socialadminstepupsession_session_expiry",
    }
    engine = create_engine("sqlite:///" + str(tmp_path / "indexes.db"))
    main.User.__table__.create(engine)
    apply(engine)
    for table, name in expected.items():
        assert name in {index["name"] for index in inspect(engine).get_indexes(table)}
    # The revision number alone must not mask a partially missing index.
    with engine.begin() as connection:
        connection.execute(text("DROP INDEX ix_socialpost_moderation"))
    with pytest.raises(RuntimeError):
        require_schema(engine)
    apply(engine)
    require_schema(engine)
    with engine.begin() as connection:
        connection.execute(text("UPDATE dental_social_revision SET version=3"))
        for name in expected.values():
            connection.execute(text(f"DROP INDEX {name}"))
    with pytest.raises(RuntimeError):
        require_schema(engine)
    apply(engine)
    require_schema(engine)
    for table, name in expected.items():
        assert name in {index["name"] for index in inspect(engine).get_indexes(table)}


def test_native_stepup_schema_advances_revision_two_contract_to_three(tmp_path):
    engine = create_engine("sqlite:///" + str(tmp_path / "compatible.db"))
    main.User.__table__.create(engine)
    apply(engine)
    with engine.begin() as connection:
        connection.execute(text("UPDATE dental_social_revision SET version=2"))
        connection.execute(text("DROP TABLE socialadminstepupsession"))
        connection.execute(text("DROP TABLE socialadminstepupchallenge"))
    with pytest.raises(RuntimeError):
        require_schema(engine)
    apply(engine)
    require_schema(engine)
    with engine.connect() as connection:
        # V90'tan beri SCHEMA_VERSION=4; revizyon 2 → GÜNCEL sözleşme aynıdır.
        from app.expert_social_schema import SCHEMA_VERSION
        assert connection.execute(
            text("SELECT version FROM dental_social_revision WHERE id=1")
        ).scalar_one() == SCHEMA_VERSION
    assert inspect(engine).has_table("socialadminstepupchallenge")
    assert inspect(engine).has_table("socialadminstepupsession")


def test_startup_rejects_missing_consultation_receipt_uniqueness(tmp_path):
    engine=create_engine('sqlite:///'+str(tmp_path/'receipt-index.db'))
    main.User.__table__.create(engine)
    apply(engine)
    with engine.begin() as c:
        c.execute(text('DROP INDEX uq_consultationrequestreceipt_key'))
    with pytest.raises(RuntimeError):
        require_schema(engine)
    apply(engine)
    require_schema(engine)
