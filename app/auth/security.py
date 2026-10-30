from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import os
import secrets
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from itsdangerous import BadSignature, URLSafeSerializer, URLSafeTimedSerializer
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import AuthSession, RateLimitBucket, User


PASSWORD_HASHER = PasswordHash.recommended()
DUMMY_PASSWORD_HASH = PASSWORD_HASHER.hash("ChurnGuard invalid account timing sentinel")
SESSION_COOKIE = "churnguard_session"
SESSION_TTL_SECONDS = int(os.getenv("SESSION_TTL_SECONDS", "43200"))


def reset_ttl_seconds() -> int:
    """Read the reset lifetime at request time so deployment env can override it."""
    minutes = os.getenv("PASSWORD_RESET_TOKEN_EXPIRY_MINUTES")
    if minutes is not None and minutes.strip():
        try:
            seconds = int(minutes) * 60
        except ValueError as exc:
            raise HTTPException(status_code=503, detail="Password reset is not configured.") from exc
    else:
        try:
            seconds = int(os.getenv("RESET_TTL_SECONDS", "1800"))
        except ValueError as exc:
            raise HTTPException(status_code=503, detail="Password reset is not configured.") from exc
    if seconds < 60 or seconds > 86400:
        raise HTTPException(status_code=503, detail="Password reset expiry must be between 1 minute and 24 hours.")
    return seconds
CSRF_HEADER = "X-CSRF-Token"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def hash_token(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_rate_scope(value: str) -> str:
    secret = os.getenv("AUTH_SECRET_KEY", "")
    if len(secret.encode("utf-8")) < 32:
        raise HTTPException(status_code=503, detail="Authentication is not configured.")
    return hmac.new(secret.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()


def _serializer(salt: str) -> URLSafeTimedSerializer:
    secret = os.getenv("AUTH_SECRET_KEY", "")
    if len(secret.encode("utf-8")) < 32:
        raise HTTPException(status_code=503, detail="Authentication is not configured.")
    return URLSafeTimedSerializer(secret, salt=salt)


def serializer() -> URLSafeTimedSerializer:
    return _serializer("churnguard-session-v1")


def csrf_serializer() -> URLSafeSerializer:
    secret = os.getenv("AUTH_SECRET_KEY", "")
    if len(secret.encode("utf-8")) < 32:
        raise HTTPException(status_code=503, detail="Authentication is not configured.")
    return URLSafeSerializer(secret, salt="churnguard-csrf-v1")


def make_csrf_token(session_token_hash: str) -> str:
    return csrf_serializer().dumps(session_token_hash)


def hash_password(password: str) -> str:
    validate_password(password)
    return PASSWORD_HASHER.hash(password)


def verify_password(password: str, encoded: str) -> bool:
    try:
        return PASSWORD_HASHER.verify(password, encoded)
    except (ValueError, TypeError):
        return False


def validate_password(password: str) -> None:
    if len(password) < 12:
        raise HTTPException(status_code=422, detail="Password must be at least 12 characters.")
    if len(password) > 128 or len(password.encode("utf-8")) > 1024:
        raise HTTPException(status_code=422, detail="Password must be 128 characters or fewer.")


def create_session(db: Session, user: User) -> tuple[str, str, AuthSession]:
    raw_token = serializer().dumps(secrets.token_urlsafe(32))
    csrf_token = make_csrf_token(hash_token(raw_token))
    now = utcnow()
    session = AuthSession(
        token_hash=hash_token(raw_token),
        csrf_hash=hash_token(csrf_token),
        user_id=user.id,
        created_at=now,
        expires_at=now + timedelta(seconds=SESSION_TTL_SECONDS),
    )
    db.add(session)
    db.commit()
    return raw_token, csrf_token, session


def lookup_session(db: Session, raw_token: str | None) -> tuple[User, AuthSession] | None:
    if not raw_token:
        return None
    try:
        serializer().loads(raw_token, max_age=SESSION_TTL_SECONDS)
    except (BadSignature, TypeError, ValueError):
        return None
    session = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(raw_token)))
    if session is None:
        return None
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= utcnow():
        return None
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        return None
    return user, session


def require_same_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if not origin:
        return
    expected = str(request.base_url).rstrip("/")
    frontend = (os.getenv("FRONTEND_URL") or os.getenv("PUBLIC_BASE_URL", "")).strip().rstrip("/")
    allowed = {expected}
    if frontend:
        parts = urlsplit(frontend)
        if parts.scheme in {"http", "https"} and parts.netloc and not parts.username and not parts.password:
            allowed.add(f"{parts.scheme}://{parts.netloc}")
    if not any(hmac.compare_digest(origin.rstrip("/"), candidate) for candidate in allowed):
        raise HTTPException(status_code=403, detail="Request origin is not allowed.")


def require_csrf(request: Request, session: AuthSession) -> None:
    supplied = request.headers.get(CSRF_HEADER, "")
    if not supplied or not hmac.compare_digest(hash_token(supplied), session.csrf_hash):
        raise HTTPException(status_code=403, detail="CSRF validation failed.")
    try:
        bound_session = csrf_serializer().loads(supplied)
    except (BadSignature, TypeError, ValueError):
        raise HTTPException(status_code=403, detail="CSRF validation failed.")
    if not hmac.compare_digest(bound_session, session.token_hash):
        raise HTTPException(status_code=403, detail="CSRF validation failed.")
    require_same_origin(request)


def check_rate_limit(db: Session, scope: str, limit: int, window_seconds: int) -> bool:
    """Persist per-action limits across app workers without storing identifiers."""
    key = hash_rate_scope(scope)
    now = utcnow()
    bucket = db.scalar(select(RateLimitBucket).where(RateLimitBucket.key_hash == key).with_for_update())
    if bucket is None:
        db.add(RateLimitBucket(key_hash=key, window_started_at=now, hits=1))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            bucket = db.scalar(select(RateLimitBucket).where(RateLimitBucket.key_hash == key).with_for_update())
            if bucket is None:
                return False
            bucket.hits += 1
            db.commit()
            return bucket.hits <= limit
        return True
    started = bucket.window_started_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    if (now - started).total_seconds() >= window_seconds:
        bucket.window_started_at = now
        bucket.hits = 1
    else:
        bucket.hits += 1
    db.commit()
    return bucket.hits <= limit


def enforce_rate_limit(db: Session, request: Request, action: str, subject: str, limit: int, window_seconds: int) -> None:
    ip = request.client.host if request.client else "unknown"
    if not check_rate_limit(db, f"{action}:ip:{ip}", limit * 3, window_seconds):
        raise HTTPException(status_code=429, detail="Please wait before trying again.")
    if not check_rate_limit(db, f"{action}:subject:{subject.casefold()}", limit, window_seconds):
        raise HTTPException(status_code=429, detail="Please wait before trying again.")
