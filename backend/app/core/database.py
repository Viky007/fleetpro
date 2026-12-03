from typing import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()


def normalize_database_url(database_url: str) -> str:
    """Normalize postgres:// or postgresql:// URLs (e.g. from Supabase) to use psycopg v3."""
    url = database_url.strip()
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://") and "+psycopg" not in url.split("://", 1)[0]:
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def _create_engine(database_url: str, *, autocommit: bool = False) -> Engine:
    url = normalize_database_url(database_url)
    if url.startswith("sqlite"):
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
        )

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine

    connect_args: dict = {}
    is_supabase = "supabase.co" in url or "supabase.com" in url
    if is_supabase and "sslmode=" not in url:
        connect_args["sslmode"] = "require"
    if ":6543/" in url:
        connect_args["prepare_threshold"] = None

    kwargs: dict = {
        "connect_args": connect_args,
        "pool_pre_ping": False,
        "pool_recycle": 240,
        "pool_size": 8 if is_supabase else 10,
        "max_overflow": 8 if is_supabase else 20,
    }
    if autocommit:
        kwargs["isolation_level"] = "AUTOCOMMIT"

    return create_engine(url, **kwargs)


engine = _create_engine(settings.DATABASE_URL, autocommit=False)
read_engine = (
    engine
    if normalize_database_url(settings.DATABASE_URL).startswith("sqlite")
    else _create_engine(settings.DATABASE_URL, autocommit=True)
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)
ReadSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=read_engine, class_=Session)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_read_db() -> Generator[Session, None, None]:
    db = ReadSessionLocal()
    try:
        yield db
    finally:
        db.close()


def warm_connection_pools() -> None:
    """Pre-establish pooled connections so the first user request avoids TLS handshake delay."""
    try:
        for eng in (read_engine, engine):
            conns = []
            for _ in range(2):
                c = eng.connect()
                c.execute(text("SELECT 1"))
                conns.append(c)
            for c in conns:
                c.close()
    except Exception:
        pass
