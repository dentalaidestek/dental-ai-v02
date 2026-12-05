"""Bounded database pools for web and provider-router processes."""
import os
from sqlalchemy.engine import make_url
from sqlmodel import create_engine
from app.database_pool import ObservedQueuePool


def create_app_engine(url: str, *, role: str = "web", allow_sqlite: bool = False):
    url = url.replace("postgres://", "postgresql://", 1) if url.startswith("postgres://") else url
    parsed = make_url(url)
    if parsed.get_backend_name() == "sqlite":
        if not allow_sqlite:
            raise RuntimeError("SQLite is restricted to explicit local development")
        return create_engine(url, connect_args={"check_same_thread": False})
    if parsed.get_backend_name() != "postgresql":
        raise RuntimeError("Unsupported database backend")
    prefix = f"DENTAL_{role.upper()}_DB"
    # Page loads fan out into authenticated HTTP probes while embedded workers
    # use the same web pool. Two slots starved short requests in production.
    # Keep router pools smaller and retain the explicit hard connection bound.
    default_size = "4" if role == "web" else "2"
    pool_size = int(os.getenv(f"{prefix}_POOL_SIZE", default_size))
    if not 1 <= pool_size <= 10:
        raise RuntimeError(f"{prefix}_POOL_SIZE must be 1..10")
    # Render prod tekrarlayan QueuePool tükenmesi (size 4, overflow 0, 5 s):
    # görsel üretimi ve ASR gibi uzun istekler havuzu doldurup diğer uçları
    # 500'e düşürüyor. Taşma bağlantıları talep anında açılır, kısa kullanım
    # sonrası kapanır; Render Postgres bağlantı sınırını zorlamaz.
    max_overflow = int(os.getenv(f"{prefix}_MAX_OVERFLOW", "8"))
    if not 0 <= max_overflow <= 20:
        raise RuntimeError(f"{prefix}_MAX_OVERFLOW must be 0..20")
    pool_timeout = int(os.getenv(f"{prefix}_POOL_TIMEOUT", "20"))
    if not 1 <= pool_timeout <= 60:
        raise RuntimeError(f"{prefix}_POOL_TIMEOUT must be 1..60")
    engine = create_engine(
        url,
        poolclass=ObservedQueuePool,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=pool_timeout,
        pool_pre_ping=True,
        pool_recycle=300,
        connect_args={"connect_timeout": 5, "application_name": f"dental-{role}"},
    )
    engine.pool.diagnostic_role = role
    return engine

