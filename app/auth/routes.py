from __future__ import annotations

from datetime import timedelta
import hmac
import logging
import os
import secrets
from urllib.parse import urlsplit

from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .database import get_db
from .mailer import send_password_reset
from .models import AuthSession, PasswordResetToken, PredictionRecord, PredictionRun, User
from .security import (
    DUMMY_PASSWORD_HASH, RESET_TTL_SECONDS, SESSION_COOKIE, SESSION_TTL_SECONDS,
    check_rate_limit, create_session, enforce_rate_limit, hash_password,
    hash_token, lookup_session, make_csrf_token, require_csrf, require_same_origin, utcnow,
    validate_password, verify_password,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["authentication"])


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str
    password: str


class ResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str


class ResetConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str
    new_password: str


from dataclasses import dataclass


@dataclass(frozen=True)
class AuthContext:
    user: User
    session: AuthSession


def normalize_email(value: str) -> str:
    try:
        return validate_email(value.strip(), check_deliverability=False).normalized.casefold()
    except EmailNotValidError as exc:
        raise HTTPException(status_code=422, detail="Enter a valid email address.") from exc


def user_payload(user: User) -> dict:
    return {"id": str(user.id), "email": user.email, "created_at": user.created_at.isoformat()}


def cookie_options() -> dict:
    return {
        "key": SESSION_COOKIE,
        "httponly": True,
        "secure": os.getenv("APP_ENV", "development").lower() == "production",
        "samesite": "lax",
        "path": "/",
        "max_age": SESSION_TTL_SECONDS,
    }


def current_auth(request: Request, db: Session = Depends(get_db)) -> AuthContext:
    pair = lookup_session(db, request.cookies.get(SESSION_COOKIE))
    if pair is None:
        raise HTTPException(status_code=401, detail="Authentication required.")
    return AuthContext(user=pair[0], session=pair[1])


def current_user(context: AuthContext = Depends(current_auth)) -> User:
    return context.user


def csrf_user(request: Request, context: AuthContext = Depends(current_auth)) -> User:
    require_csrf(request, context.session)
    return context.user


def _safe_reset_base(request: Request) -> str:
    configured = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if os.getenv("APP_ENV", "development").lower() == "production":
        parts = urlsplit(configured)
        if parts.scheme != "https" or not parts.netloc or parts.username or parts.password:
            raise RuntimeError("PUBLIC_BASE_URL must be configured with HTTPS")
        return configured
    if configured:
        return configured
    return str(request.base_url).rstrip("/")


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: Credentials, request: Request, db: Session = Depends(get_db)):
    require_same_origin(request)
    ip = request.client.host if request.client else "unknown"
    if not check_rate_limit(db, f"register:ip:{ip}", 5, 3600):
        raise HTTPException(status_code=429, detail="Please wait before trying again.")
    email = normalize_email(payload.email)
    password_hash = hash_password(payload.password)
    user = User(email=email, password_hash=password_hash, is_active=True)
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists.") from exc
    return {"message": "Account created. You can now sign in."}


@router.post("/login")
def login(payload: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    require_same_origin(request)
    try:
        email = normalize_email(payload.email)
    except HTTPException:
        email = payload.email.strip().casefold()
    enforce_rate_limit(db, request, "login", email, 5, 900)
    user = db.scalar(select(User).where(User.email == email))
    encoded = user.password_hash if user else DUMMY_PASSWORD_HASH
    valid = verify_password(payload.password, encoded)
    if user is None or not valid or not user.is_active:
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    old = lookup_session(db, request.cookies.get(SESSION_COOKIE))
    if old:
        db.delete(old[1])
        db.commit()
    raw_token, csrf_token, _ = create_session(db, user)
    response.set_cookie(value=raw_token, **cookie_options())
    return {"user": user_payload(user), "csrf_token": csrf_token}


@router.get("/csrf")
def csrf_token(context: AuthContext = Depends(current_auth), db: Session = Depends(get_db)):
    token = make_csrf_token(context.session.token_hash)
    token_hash = hash_token(token)
    if not hmac.compare_digest(context.session.csrf_hash, token_hash):
        # Upgrade sessions created with the previous timestamped CSRF format.
        context.session.csrf_hash = token_hash
        db.commit()
    return {"csrf_token": token}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    raw_token = request.cookies.get(SESSION_COOKIE)
    pair = lookup_session(db, raw_token)
    if pair:
        require_csrf(request, pair[1])
        db.delete(pair[1])
        db.commit()
    response.delete_cookie(
        SESSION_COOKIE,
        path="/",
        secure=os.getenv("APP_ENV", "development").lower() == "production",
        httponly=True,
        samesite="lax",
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me")
def get_profile(user: User = Depends(current_user)):
    return user_payload(user)


@router.post("/password-reset/request")
async def request_password_reset(payload: ResetRequest, request: Request, db: Session = Depends(get_db)):
    require_same_origin(request)
    generic = {"message": "If an account matches that email, reset instructions will be sent."}
    email = normalize_email(payload.email)
    ip = request.client.host if request.client else "unknown"
    if not check_rate_limit(db, f"reset:ip:{ip}", 10, 3600):
        return generic
    if not check_rate_limit(db, f"reset:email:{email}", 3, 3600):
        return generic
    user = db.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
    if user is None:
        return generic

    token = secrets.token_urlsafe(32)
    now = utcnow()
    db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id))
    db.add(PasswordResetToken(
        token_hash=hash_token(token),
        user_id=user.id,
        created_at=now,
        expires_at=now + timedelta(seconds=RESET_TTL_SECONDS),
    ))
    db.commit()
    try:
        reset_url = f"{_safe_reset_base(request)}/reset-password#token={token}"
        await send_password_reset(email, reset_url)
    except Exception:
        logger.warning("Password reset link could not be prepared")
    if (
        os.getenv("APP_ENV", "development").lower() == "development"
        and os.getenv("AUTH_EXPOSE_RESET_TOKEN", "false").lower() == "true"
    ):
        return {**generic, "development_reset_token": token}
    return generic


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: ResetConfirmation, request: Request, db: Session = Depends(get_db)):
    require_same_origin(request)
    if len(payload.token) > 256:
        raise HTTPException(status_code=400, detail="Reset link is invalid or expired.")
    validate_password(payload.new_password)
    token_hash = hash_token(payload.token)
    reset = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash).with_for_update())
    if reset is None or reset.used_at is not None:
        raise HTTPException(status_code=400, detail="Reset link is invalid or expired.")
    expires_at = reset.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=utcnow().tzinfo)
    if expires_at <= utcnow():
        raise HTTPException(status_code=400, detail="Reset link is invalid or expired.")
    user = db.get(User, reset.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=400, detail="Reset link is invalid or expired.")
    reset.used_at = utcnow()
    user.password_hash = hash_password(payload.new_password)
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    db.commit()
    return {"message": "Password updated. Please sign in again."}


def get_history(db: Session, user: User, limit: int, offset: int) -> dict:
    runs = db.scalars(
        select(PredictionRun)
        .where(PredictionRun.user_id == user.id)
        .order_by(PredictionRun.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    output = []
    for run in runs:
        records = db.scalars(
            select(PredictionRecord).where(PredictionRecord.run_id == run.id).limit(10)
        ).all()
        output.append({
            "id": str(run.id),
            "prediction_type": run.prediction_type,
            "row_count": run.row_count,
            "created_at": run.created_at.isoformat(),
            "results": [
                {"prediction": record.prediction,
                 "churn_probability": record.churn_probability,
                 "risk_level": record.risk_level,
                 "retention_recommendations": record.recommendations}
                for record in records
            ],
        })
    return {"items": output, "limit": limit, "offset": offset}


@router.get("/history")
def prediction_history(limit: int = 25, offset: int = 0, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if limit < 1 or limit > 100 or offset < 0:
        raise HTTPException(status_code=422, detail="Use a limit from 1 to 100 and a non-negative offset.")
    return get_history(db, user, limit, offset)


@router.delete("/history/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_history(run_id: str, request: Request, user: User = Depends(csrf_user), db: Session = Depends(get_db)):
    try:
        from uuid import UUID
        identifier = UUID(run_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="History record not found.") from exc
    run = db.scalar(select(PredictionRun).where(PredictionRun.id == identifier, PredictionRun.user_id == user.id))
    if run is None:
        raise HTTPException(status_code=404, detail="History record not found.")
    db.delete(run)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
