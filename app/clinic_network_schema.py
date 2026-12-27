"""KlinikArkadaşım schema migration, independent from the baseline revision.

Mirrors app/expert_social_schema.py: advisory-lock-guarded additive table
creation with a dedicated revision record, then a strict require_schema check
that fails closed before the feature is served.
"""

import logging

from sqlalchemy import inspect, text
from app.clinic_network_models import CLINIC_NETWORK_MODELS

logger = logging.getLogger(__name__)

# Additive tables advance the clinic network extension to revision one.
SCHEMA_VERSION = 1
REQUIRED_TABLES = tuple(model.__tablename__ for model in CLINIC_NETWORK_MODELS)
# Real Index() objects only; named unique constraints are verified separately
# because SQLite reports them as constraints, not indexes.
REQUIRED_INDEXES = {
    "clinicjoblisting": "ix_clinicjoblisting_feed",
    "clinicpartnershipoffer": "ix_clinicpartnershipoffer_receiver",
    "professionalmessage": "ix_professionalmessage_feed",
    "clinicjobapplication": "ix_clinicjobapplication_listing",
    "clinicnetworkreport": "ix_clinicnetworkreport_moderation",
}
REQUIRED_UNIQUE_CONSTRAINTS = {
    "professionalconversation": "uq_professionalconversation_pair",
    "professionalmessage": "uq_professionalmessage_idem",
    "clinicmembership": "uq_clinicmembership_pair",
    "clinicjobapplication": "uq_clinicjobapplication_pair",
    "clinicpartnershipoffer": "uq_clinicpartnershipoffer_idem",
    "clinicpartnershipprofile": "uq_clinicpartnershipprofile_user",
}

# Dedicated advisory lock id; never reuse another migration's lock.
_ADVISORY_LOCK_ID = 71048236


def apply(engine):
    logger.warning("clinic_network.schema begin version=%s", SCHEMA_VERSION)
    with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            conn.execute(text("SET LOCAL lock_timeout = '10s'"))
            conn.execute(text("SET LOCAL statement_timeout = '60s'"))
            conn.execute(text("SELECT pg_advisory_xact_lock(%d)" % _ADVISORY_LOCK_ID))
        for model in CLINIC_NETWORK_MODELS:
            model.__table__.create(conn, checkfirst=True)
            # Table.create(checkfirst=True) skips indexes on existing tables.
            # Upgrades must install indexes as well as brand-new tables.
            for index in model.__table__.indexes:
                index.create(conn, checkfirst=True)
        conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS dental_clinic_network_revision "
                "(id INTEGER PRIMARY KEY, version INTEGER NOT NULL)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO dental_clinic_network_revision(id,version) VALUES(1,:version) "
                "ON CONFLICT(id) DO UPDATE SET version=excluded.version"
            ),
            {"version": SCHEMA_VERSION},
        )
    require_schema(engine)
    logger.warning("clinic_network.schema ready version=%s", SCHEMA_VERSION)


def require_schema(engine):
    try:
        with engine.connect() as conn:
            revision = conn.execute(
                text("SELECT version FROM dental_clinic_network_revision WHERE id=1")
            ).scalar()
            inspector = inspect(conn)
            tables = set(inspector.get_table_names())
            complete = all(table in tables for table in REQUIRED_TABLES)
            indexed = False
            constrained = False
            if complete:
                indexes = inspector.get_multi_indexes(
                    filter_names=list(REQUIRED_INDEXES.keys())
                )
                indexed = all(
                    name in {index["name"] for index in indexes.get((None, table), [])}
                    for table, name in REQUIRED_INDEXES.items()
                )
                constrained = True
                for table, name in REQUIRED_UNIQUE_CONSTRAINTS.items():
                    names = {
                        constraint.get("name")
                        for constraint in inspector.get_unique_constraints(table)
                    }
                    if name not in names:
                        constrained = False
                        break
        if revision != SCHEMA_VERSION or not complete or not indexed or not constrained:
            raise RuntimeError("revision/table/index/constraint mismatch")
    except Exception as exc:
        raise RuntimeError(
            "Clinic network schema is missing; run python -m app.migrate before "
            "starting the web service"
        ) from exc
