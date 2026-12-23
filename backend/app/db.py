from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

settings = get_settings()

engine = create_engine(
    settings.database_url,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_pool_size,
    pool_pre_ping=True,      # serverless Postgres (Neon) drops idle connections
    pool_recycle=300,
    hide_parameters=True,    # database errors end up in the logs, and must not take emails or hashes there
    # prepare_threshold=None keeps pooled (PgBouncer) connection strings working; the timeout makes an
    # unreachable database fail fast instead of hanging requests and the status page.
    connect_args={"prepare_threshold": None, "connect_timeout": 10},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
