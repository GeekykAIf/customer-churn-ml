"""Local-only password-reset rate-limit maintenance helpers."""

import os

from sqlalchemy import delete
from sqlalchemy.engine import make_url

from .database import get_session_factory, normalize_database_url
from .models import RateLimitBucket
from .routes import normalize_email
from .security import hash_rate_scope


LOCAL_RESET_IPS = ("127.0.0.1", "::1", "localhost")


def _require_local_development_database() -> None:
    if os.getenv("APP_ENV", "").strip().lower() != "development":
        raise RuntimeError("Password-reset rate-limit clearing is available only in local development.")

    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise RuntimeError("A local development database must be configured.")
    parsed = make_url(normalize_database_url(database_url))
    if parsed.get_backend_name() == "sqlite":
        return
    if parsed.host not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("Password-reset rate-limit clearing requires a local database.")


def clear_local_password_reset_buckets(email: str) -> None:
    """Clear one email bucket and local-loopback IP buckets; never return bucket data."""
    _require_local_development_database()
    normalized_email = normalize_email(email)
    scopes = [f"reset:email:{normalized_email}"]
    scopes.extend(f"reset:ip:{ip}" for ip in LOCAL_RESET_IPS)
    key_hashes = [hash_rate_scope(scope) for scope in scopes]

    with get_session_factory()() as db:
        db.execute(delete(RateLimitBucket).where(RateLimitBucket.key_hash.in_(key_hashes)))
        db.commit()
