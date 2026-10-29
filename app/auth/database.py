from functools import lru_cache
import os

from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


def normalize_database_url(value: str) -> str:
    if value.startswith("postgres://"):
        return "postgresql+psycopg://" + value.removeprefix("postgres://")
    if value.startswith("postgresql://"):
        return "postgresql+psycopg://" + value.removeprefix("postgresql://")
    return value


@lru_cache(maxsize=4)
def engine_for_url(database_url: str):
    url = normalize_database_url(database_url)
    parsed = make_url(url)
    if os.getenv("APP_ENV", "development").lower() == "production" and parsed.get_backend_name() != "postgresql":
        raise HTTPException(status_code=503, detail="PostgreSQL must be configured for production authentication storage.")
    options = {"pool_pre_ping": True}
    if parsed.get_backend_name() == "sqlite":
        options["connect_args"] = {"check_same_thread": False, "timeout": 5}
        if parsed.database in (None, "", ":memory:"):
            options["poolclass"] = StaticPool
    else:
        options.update({"pool_size": 5, "max_overflow": 5, "connect_args": {"connect_timeout": 5}})
    engine = create_engine(url, **options)
    if parsed.get_backend_name() == "sqlite":
        @event.listens_for(engine, "connect")
        def enable_sqlite_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return engine


def get_session_factory():
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise HTTPException(status_code=503, detail="Authentication storage is not configured.")
    if os.getenv("APP_ENV", "development").lower() == "production":
        parsed = make_url(normalize_database_url(database_url))
        if parsed.get_backend_name() != "postgresql":
            raise HTTPException(status_code=503, detail="PostgreSQL must be configured for production authentication storage.")
    return sessionmaker(bind=engine_for_url(database_url), expire_on_commit=False, class_=Session)


def get_db():
    factory = get_session_factory()
    db = factory()
    try:
        yield db
    except SQLAlchemyError:
        db.rollback()
        raise
    finally:
        db.close()
