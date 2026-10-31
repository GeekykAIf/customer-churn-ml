from datetime import timedelta
import os

import pytest
from itsdangerous import URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from urllib.parse import parse_qs, urlsplit

from app.auth.database import engine_for_url, get_db, get_session_factory
from app.auth.models import AuthSession, PasswordResetToken, PredictionRun, User
from app.auth.security import SESSION_COOKIE, hash_token, lookup_session, utcnow
from app.main import app


def test_registration_hashes_password_and_normalizes_email(client):
    response = client.post("/auth/register", json={
        "email": " New.User@Example.com ",
        "password": "long-safe-password-123",
    })
    assert response.status_code == 201
    with get_session_factory()() as db:
        user = db.scalar(select(User).where(User.email == "new.user@example.com"))
        assert user is not None
        assert user.password_hash != "long-safe-password-123"
        assert user.password_hash.startswith("$argon2")


def test_registration_rejects_duplicate_email(client):
    response = client.post("/auth/register", json={
        "email": "TEST@example.com",
        "password": "long-safe-password-123",
    })
    assert response.status_code == 409
    assert "already exists" in response.json()["detail"]


@pytest.mark.parametrize("email,password", [
    ("not-an-email", "long-safe-password-123"),
    ("valid@example.com", "short"),
])
def test_registration_rejects_invalid_email_or_password(client, email, password):
    response = client.post("/auth/register", json={"email": email, "password": password})
    assert response.status_code == 422


def test_login_cookie_and_generic_invalid_credentials(client):
    response = client.post("/auth/login", json={
        "email": "test@example.com",
        "password": "correct-horse-battery-staple",
    })
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/" in cookie
    assert "secure" not in cookie  # APP_ENV=test uses local HTTP.
    assert "csrf_token" in response.json()

    wrong = client.post("/auth/login", json={"email": "test@example.com", "password": "wrong-password"})
    unknown = client.post("/auth/login", json={"email": "missing@example.com", "password": "wrong-password"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_logout_invalidates_session_and_is_repeatable(client):
    token = client.cookies.get(SESSION_COOKIE)
    assert client.get("/auth/me").status_code == 200
    response = client.post("/auth/logout", headers={"X-CSRF-Token": client.headers["X-CSRF-Token"]})
    assert response.status_code == 204
    assert client.get("/auth/me").status_code == 401
    assert client.post("/auth/logout").status_code == 204
    with get_session_factory()() as db:
        assert db.get(AuthSession, hash_token(token)) is None


def test_unauthenticated_analysis_routes_reject_access(fresh_client):
    assert fresh_client.get("/dashboard", follow_redirects=False).status_code == 303
    assert fresh_client.get("/profile", follow_redirects=False).status_code == 303
    assert fresh_client.get("/history", follow_redirects=False).status_code == 303
    assert fresh_client.get("/auth/me").status_code == 401
    assert fresh_client.get("/metrics").status_code == 401
    assert fresh_client.get("/shap/global").status_code == 401
    assert fresh_client.post("/predict", json={}).status_code == 401
    assert fresh_client.post("/explain", json={}).status_code == 401
    assert fresh_client.post("/predict/csv", files={"file": ("a.csv", b"x", "text/csv")}).status_code == 401
    assert fresh_client.get("/").status_code == 200
    assert fresh_client.get("/health").status_code == 200



def test_session_expiry_is_enforced(client):
    token = client.cookies.get(SESSION_COOKIE)
    with get_session_factory()() as db:
        session = db.get(AuthSession, hash_token(token))
        session.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    assert client.get("/auth/me").status_code == 401


def test_production_cookie_and_database_settings(monkeypatch):
    from fastapi import HTTPException
    from app.auth.database import engine_for_url, get_db, get_session_factory
    from app.auth.routes import cookie_options

    monkeypatch.setenv("APP_ENV", "production")
    assert cookie_options()["secure"] is True
    monkeypatch.setenv("FRONTEND_URL", "https://app.example")
    monkeypatch.setenv("BACKEND_URL", "https://api.example")
    assert cookie_options()["samesite"] == "none"
    monkeypatch.setenv("DATABASE_URL", "sqlite+pysqlite:///:memory:")
    with pytest.raises(HTTPException) as exc:
        get_session_factory()
    assert exc.value.status_code == 503


def test_csrf_token_is_stable_for_tabs_sharing_a_session(client):
    first = client.get("/auth/csrf").json()["csrf_token"]
    second = client.get("/auth/csrf").json()["csrf_token"]
    assert first == second
    response = client.post("/auth/logout", headers={"X-CSRF-Token": first})
    assert response.status_code == 204


def test_csrf_endpoint_upgrades_existing_timed_token_hash(client):
    legacy_serializer = URLSafeTimedSerializer(
        os.environ["AUTH_SECRET_KEY"], salt="churnguard-csrf-v1"
    )
    with get_session_factory()() as db:
        session = db.get(AuthSession, hash_token(client.cookies.get(SESSION_COOKIE)))
        session.csrf_hash = hash_token(legacy_serializer.dumps(session.token_hash))
        db.commit()

    token = client.get("/auth/csrf").json()["csrf_token"]
    with get_session_factory()() as db:
        session = db.get(AuthSession, hash_token(client.cookies.get(SESSION_COOKIE)))
        assert session.csrf_hash == hash_token(token)
    assert client.post("/auth/logout", headers={"X-CSRF-Token": token}).status_code == 204



def test_auth_state_changes_reject_cross_origin_requests(client):
    response = client.post(
        "/auth/login",
        json={"email": "test@example.com", "password": "correct-horse-battery-staple"},
        headers={"Origin": "https://attacker.invalid"},
    )
    assert response.status_code == 403


def test_login_attempts_are_rate_limited(client):
    statuses = [
        client.post("/auth/login", json={"email": "test@example.com", "password": "incorrect-password"}).status_code
        for _ in range(5)
    ]
    assert statuses[:4] == [401, 401, 401, 401]
    assert statuses[4] == 429


def _prediction_customer():
    return {
        "gender": "Female", "SeniorCitizen": 0, "Partner": "Yes", "Dependents": "No",
        "tenure": 12, "PhoneService": "Yes", "MultipleLines": "No", "InternetService": "DSL",
        "OnlineSecurity": "Yes", "OnlineBackup": "No", "DeviceProtection": "No", "TechSupport": "Yes",
        "StreamingTV": "No", "StreamingMovies": "No", "Contract": "Month-to-month",
        "PaperlessBilling": "Yes", "PaymentMethod": "Electronic check", "MonthlyCharges": 70.0,
        "TotalCharges": 840.0,
    }


def test_csrf_token_from_endpoint_authenticates_prediction(client, monkeypatch):
    import app.main as main

    monkeypatch.setattr(main, "predict_dataframe", lambda _df: [{
        "prediction": "No Churn", "churn_probability": 0.12, "risk_level": "Low",
        "retention_recommendations": [],
    }])
    token = client.get("/auth/csrf").json()["csrf_token"]
    response = client.post(
        "/predict", json=_prediction_customer(), headers={"X-CSRF-Token": token}
    )
    assert response.status_code == 200
    assert response.json()["prediction"] == "No Churn"


def test_csrf_token_from_another_session_is_rejected(client, fresh_client):
    login = fresh_client.post("/auth/login", json={
        "email": "test@example.com", "password": "correct-horse-battery-staple",
    })
    assert login.status_code == 200
    other_session_token = fresh_client.get("/auth/csrf").json()["csrf_token"]

    response = client.post(
        "/predict", json=_prediction_customer(),
        headers={"X-CSRF-Token": other_session_token},
    )
    assert response.status_code == 403


@pytest.mark.parametrize("csrf_header", [None, "invalid-token"])
def test_csrf_prediction_rejects_missing_or_invalid_tokens(client, csrf_header):
    headers = {}
    if csrf_header is None:
        client.headers.pop("X-CSRF-Token", None)
    else:
        headers["X-CSRF-Token"] = csrf_header
    response = client.post("/predict", json=_prediction_customer(), headers=headers)
    assert response.status_code == 403


def test_password_reset_response_is_generic_and_email_is_mocked(client, monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("AUTH_EXPOSE_RESET_TOKEN", "true")
    monkeypatch.setenv("FRONTEND_URL", "https://churnguard.example")
    test_factory = sessionmaker(bind=engine_for_url("sqlite+pysqlite:///:memory:"), expire_on_commit=False)

    def test_database():
        db = test_factory()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setitem(app.dependency_overrides, get_db, test_database)
    sent = []

    async def fake_send(email, url):
        sent.append((email, url))
        return True

    monkeypatch.setattr("app.auth.routes.send_password_reset", fake_send)
    known = client.post("/auth/password-reset/request", json={"email": "test@example.com"})
    unknown = client.post("/auth/password-reset/request", json={"email": "other@example.com"})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()
    assert "development_reset_token" not in known.text
    assert "token=" not in known.text
    assert len(sent) == 1
    assert sent[0][1].startswith("https://churnguard.example/reset-password#token=")
    assert "?token=" not in sent[0][1]
    with test_factory() as db:
        token = sent[0][1].split("token=", 1)[1]
        assert db.get(PasswordResetToken, hash_token(token)) is not None
        assert db.get(PasswordResetToken, token) is None


def test_password_reset_rejects_malformed_email(client):
    response = client.post("/auth/password-reset/request", json={"email": "not-an-email"})
    assert response.status_code == 422


def test_auth_pages_include_reset_controls_and_api_configuration(client, monkeypatch):
    monkeypatch.setenv("BACKEND_URL", "https://api.churnguard.example")
    page = client.get("/reset-password")
    assert page.status_code == 200
    assert 'content="https://api.churnguard.example"' in page.text
    assert 'id="confirm-password"' in page.text
    assert 'data-toggle-password="new-password"' in page.text
    assert 'name="referrer" content="no-referrer"' in page.text
    assert "Continue to password reset" not in page.text
    assert "Continue to password reset" not in client.get("/static/js/auth.js").text


def test_auth_page_branding_and_theme_control_are_separate(client):
    page = client.get("/login")
    assert page.status_code == 200
    assert '<div class="auth-card-actions">' in page.text
    assert page.text.index('id="theme-toggle"') < page.text.index('class="brand-copy"')
    assert "Customer intelligence" in page.text
    assert 'class="brand-logo">C' not in page.text


@pytest.mark.parametrize("backend_url", ["__BACKEND_URL__", "null", "not a url", "https://api.example/path"])
def test_invalid_backend_base_falls_back_to_same_origin(client, monkeypatch, backend_url):
    monkeypatch.setenv("BACKEND_URL", backend_url)
    page = client.get("/forgot-password")
    assert page.status_code == 200
    assert '<meta name="api-base-url" content="">' in page.text
    script = client.get("/static/js/auth.js")
    assert "new URL(window.location.href)" in script.text
    assert "new URL(relativePath, `${resolvedApiBaseUrl}/`)" in script.text


def test_missing_backend_url_uses_same_origin_fallback(client, monkeypatch):
    monkeypatch.delenv("BACKEND_URL", raising=False)
    page = client.get("/forgot-password")
    assert page.status_code == 200
    assert '<meta name="api-base-url" content="">' in page.text


def test_password_reset_generic_response_when_email_delivery_is_unavailable(client, monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("FRONTEND_URL", "https://churnguard.example")
    monkeypatch.setenv("AUTH_EXPOSE_RESET_TOKEN", "false")

    async def unavailable(_email, _url):
        return False

    monkeypatch.setattr("app.auth.routes.send_password_reset", unavailable)
    known = client.post("/auth/password-reset/request", json={"email": "test@example.com"})
    unknown = client.post("/auth/password-reset/request", json={"email": "missing@example.com"})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()
    assert "sent" not in known.json()["message"].lower()
    assert "development_reset_token" not in known.json()
    with get_session_factory()() as db:
        assert db.scalar(select(PasswordResetToken)) is None


def test_registered_active_user_reaches_mailer_and_success_keeps_token_valid(client, monkeypatch):
    monkeypatch.setenv("FRONTEND_URL", "https://churnguard.example")
    sent = []

    async def successful_delivery(email, reset_url):
        sent.append((email, reset_url))
        return True

    monkeypatch.setattr("app.auth.routes.send_password_reset", successful_delivery)
    response = client.post("/auth/password-reset/request", json={"email": "TEST@example.com"})
    assert response.status_code == 200
    assert "token=" not in response.text
    assert len(sent) == 1
    assert sent[0][0] == "test@example.com"
    token = sent[0][1].split("token=", 1)[1]
    with get_session_factory()() as db:
        reset = db.get(PasswordResetToken, hash_token(token))
        assert reset is not None
        assert reset.used_at is None
        expires_at = reset.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=utcnow().tzinfo)
        assert expires_at > utcnow()


@pytest.mark.parametrize("ip_allowed,email_allowed,expected_reason", [
    (False, True, "ip_rate_limit"),
    (True, False, "email_rate_limit"),
])
def test_reset_rate_limit_prevents_mailer_call(client, monkeypatch, caplog, ip_allowed, email_allowed, expected_reason):
    from app.auth import routes

    monkeypatch.setenv("APP_ENV", "development")
    caplog.set_level("INFO", logger="app.auth.routes")
    outcomes = iter([ip_allowed, email_allowed])
    monkeypatch.setattr(routes, "check_rate_limit", lambda *_args: next(outcomes))
    called = []

    async def should_not_send(*_args):
        called.append(True)
        return True

    monkeypatch.setattr(routes, "send_password_reset", should_not_send)
    response = client.post("/auth/password-reset/request", json={"email": "test@example.com"})
    assert response.status_code == 200
    assert called == []
    assert f"reason={expected_reason}" in caplog.text
    assert "test@example.com" not in caplog.text


def test_password_reset_uses_separate_ip_and_email_limits(client, monkeypatch):
    from app.auth import routes

    calls = []

    def record_limit(db, scope, limit, window_seconds):
        calls.append((scope, limit, window_seconds))
        return True

    monkeypatch.setattr(routes, "check_rate_limit", record_limit)
    response = client.post("/auth/password-reset/request", json={"email": "test@example.com"})
    assert response.status_code == 200
    assert calls == [
        ("reset:ip:testclient", 10, 3600),
        ("reset:email:test@example.com", 7, 3600),
    ]


def test_local_rate_limit_tool_clears_only_reset_email_and_loopback_buckets(monkeypatch):
    from app.auth.dev_rate_limits import clear_local_password_reset_buckets
    from app.auth.security import hash_rate_scope
    from app.auth.models import RateLimitBucket

    monkeypatch.setenv("APP_ENV", "development")
    scopes = (
        "reset:email:test@example.com",
        "reset:ip:127.0.0.1",
        "reset:ip:::1",
        "login:email:test@example.com",
        "reset:ip:10.0.0.8",
    )
    with get_session_factory().begin() as db:
        for scope in scopes:
            db.add(RateLimitBucket(
                key_hash=hash_rate_scope(scope),
                window_started_at=utcnow(),
                hits=4,
            ))

    assert clear_local_password_reset_buckets(" TEST@example.com ") is None
    with get_session_factory()() as db:
        for scope in scopes[:3]:
            assert db.get(RateLimitBucket, hash_rate_scope(scope)) is None
        for scope in scopes[3:]:
            assert db.get(RateLimitBucket, hash_rate_scope(scope)) is not None


def test_local_rate_limit_tool_is_unavailable_in_production(monkeypatch):
    from app.auth.dev_rate_limits import clear_local_password_reset_buckets
    from app.auth.models import RateLimitBucket
    from app.auth.security import hash_rate_scope

    scope = "reset:email:test@example.com"
    with get_session_factory().begin() as db:
        db.add(RateLimitBucket(key_hash=hash_rate_scope(scope), window_started_at=utcnow(), hits=4))

    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(RuntimeError, match="only in local development"):
        clear_local_password_reset_buckets("test@example.com")
    monkeypatch.setenv("APP_ENV", "development")
    with get_session_factory()() as db:
        assert db.get(RateLimitBucket, hash_rate_scope(scope)) is not None


def test_local_rate_limit_cli_refuses_production_before_prompting(monkeypatch, capsys):
    import scripts.reset_local_password_reset_limits as cli

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setattr(cli, "getpass", lambda *_args: pytest.fail("must not prompt in production"))
    assert cli.main() == 1
    assert "local password-reset limits" in capsys.readouterr().err


def test_local_rate_limit_tool_rejects_nonlocal_database(monkeypatch):
    from app.auth.dev_rate_limits import clear_local_password_reset_buckets

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:password@db.example.invalid:5432/app")
    with pytest.raises(RuntimeError, match="requires a local database"):
        clear_local_password_reset_buckets("test@example.com")


def test_smtp_exception_does_not_expose_token_or_leave_reset_usable(client, monkeypatch):
    async def smtp_failure(_email, _url):
        raise RuntimeError("provider response may contain sensitive details")

    monkeypatch.setattr("app.auth.routes.send_password_reset", smtp_failure)
    response = client.post("/auth/password-reset/request", json={"email": "test@example.com"})
    assert response.status_code == 200
    assert "token" not in response.text.lower()
    with get_session_factory()() as db:
        assert db.scalar(select(PasswordResetToken)) is None


def test_password_reset_ttl_environment_setting(monkeypatch):
    from app.auth.security import reset_ttl_seconds

    monkeypatch.setenv("PASSWORD_RESET_TOKEN_EXPIRY_MINUTES", "15")
    assert reset_ttl_seconds() == 900


def test_password_reset_defaults_to_thirty_minutes(monkeypatch):
    from app.auth.security import reset_ttl_seconds

    monkeypatch.delenv("PASSWORD_RESET_TOKEN_EXPIRY_MINUTES", raising=False)
    monkeypatch.delenv("RESET_TTL_SECONDS", raising=False)
    assert reset_ttl_seconds() == 1800


def development_reset_token(client, monkeypatch):
    sent = []

    async def capture_reset_email(email, url):
        sent.append((email, url))
        return True

    monkeypatch.setattr("app.auth.routes.send_password_reset", capture_reset_email)
    response = client.post("/auth/password-reset/request", json={"email": "test@example.com"})
    assert response.status_code == 200
    token = sent[0][1].split("token=", 1)[1]
    assert "development_reset_token" not in response.json()
    assert token not in response.text
    with get_session_factory()() as db:
        assert db.get(PasswordResetToken, hash_token(token)) is not None
        assert db.get(PasswordResetToken, token) is None
    return token


def test_password_reset_rejects_invalid_and_expired_tokens(client, monkeypatch):
    invalid = client.post("/auth/password-reset/confirm", json={
        "token": "bad", "new_password": "long-safe-password-123",
        "confirm_password": "long-safe-password-123",
    })
    assert invalid.status_code == 400
    malformed = client.post("/auth/password-reset/confirm", json={
        "token": "x" * 257, "new_password": "long-safe-password-123",
        "confirm_password": "long-safe-password-123",
    })
    assert malformed.status_code == 400

    token = development_reset_token(client, monkeypatch)
    with get_session_factory()() as db:
        reset = db.get(PasswordResetToken, hash_token(token))
        reset.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    expired = client.post("/auth/password-reset/confirm", json={
        "token": token, "new_password": "long-safe-password-123",
        "confirm_password": "long-safe-password-123",
    })
    assert expired.status_code == 400


def test_confirmation_diagnostics_name_failure_stage_without_logging_token(client, monkeypatch, caplog):
    monkeypatch.setenv("APP_ENV", "development")
    caplog.set_level("INFO", logger="app.auth.routes")
    token = "private-diagnostic-token"
    response = client.post("/auth/password-reset/confirm", json={
        "token": token,
        "new_password": "long-safe-password-123",
        "confirm_password": "long-safe-password-123",
    })
    assert response.status_code == 400
    assert "reason=token_not_found" in caplog.text
    assert token not in caplog.text


def test_password_reset_is_single_use_and_invalidates_sessions(client, fresh_client, monkeypatch):
    token = development_reset_token(client, monkeypatch)
    old_session = client.cookies.get(SESSION_COOKIE)
    mismatch = client.post("/auth/password-reset/confirm", json={
        "token": token, "new_password": "new-safe-password-456",
        "confirm_password": "different-safe-password-789",
    })
    assert mismatch.status_code == 422
    updated = client.post("/auth/password-reset/confirm", json={
        "token": token, "new_password": "new-safe-password-456",
        "confirm_password": "new-safe-password-456",
    })
    assert updated.status_code == 200
    old_password = fresh_client.post("/auth/login", json={
        "email": "test@example.com", "password": "correct-horse-battery-staple",
    })
    assert old_password.status_code == 401
    reused = client.post("/auth/password-reset/confirm", json={
        "token": token, "new_password": "other-safe-password-789",
        "confirm_password": "other-safe-password-789",
    })
    assert reused.status_code == 400

    fresh_client.cookies.set(SESSION_COOKIE, old_session)
    assert fresh_client.get("/auth/me").status_code == 401
    login = fresh_client.post("/auth/login", json={"email": "test@example.com", "password": "new-safe-password-456"})
    assert login.status_code == 200
    with get_session_factory()() as db:
        user = db.scalar(select(User).where(User.email == "test@example.com"))
        assert user.password_hash != "new-safe-password-456"
        assert user.password_hash.startswith("$argon2")


def test_generated_email_token_completes_reset_and_cannot_be_reused(client, monkeypatch):
    sent = []

    async def capture_email(email, reset_url):
        sent.append((email, reset_url))
        return True

    monkeypatch.setattr("app.auth.routes.send_password_reset", capture_email)
    requested = client.post("/auth/password-reset/request", json={"email": "test@example.com"})
    assert requested.status_code == 200
    assert "token=" not in requested.text
    assert len(sent) == 1

    reset_url = sent[0][1]
    parsed_url = urlsplit(reset_url)
    assert parsed_url.path == "/reset-password"
    assert not parsed_url.query
    extracted = parse_qs(parsed_url.fragment).get("token", [])
    assert len(extracted) == 1
    token = extracted[0]
    with get_session_factory()() as db:
        reset = db.get(PasswordResetToken, hash_token(token))
        assert reset is not None
        assert db.get(PasswordResetToken, token) is None

    payload = {
        "token": token,
        "new_password": "reset-password-roundtrip-123",
        "confirm_password": "reset-password-roundtrip-123",
    }
    completed = client.post("/auth/password-reset/confirm", json=payload)
    assert completed.status_code == 200
    with get_session_factory()() as db:
        user = db.scalar(select(User).where(User.email == "test@example.com"))
        assert user.password_hash.startswith("$argon2")
    reused = client.post("/auth/password-reset/confirm", json=payload)
    assert reused.status_code == 400


def test_real_email_button_frontend_payload_resets_password_end_to_end(client, fresh_client, monkeypatch):
    import json
    import re
    import subprocess
    from html.parser import HTMLParser
    from pathlib import Path
    from urllib.parse import urlsplit

    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("FRONTEND_URL", "http://testserver")
    monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("SMTP_PORT", "1025")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "security@churnguard.local")
    monkeypatch.setenv("SMTP_STARTTLS", "false")
    monkeypatch.setenv("SMTP_USE_TLS", "false")
    for key in ("EMAIL_HOST", "EMAIL_FROM", "EMAIL_PORT"):
        monkeypatch.delenv(key, raising=False)

    delivered_messages = []

    async def capture_smtp(message, **_kwargs):
        delivered_messages.append(message)

    monkeypatch.setattr("app.auth.mailer.aiosmtplib.send", capture_smtp)
    response = client.post("/auth/password-reset/request", json={"email": "test@example.com"})
    assert response.status_code == 200
    assert len(delivered_messages) == 1

    class AnchorParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.hrefs = []

        def handle_starttag(self, tag, attrs):
            if tag == "a":
                self.hrefs.extend(value for name, value in attrs if name == "href")

    html = delivered_messages[0].get_body(preferencelist=("html",)).get_content()
    plain = delivered_messages[0].get_body(preferencelist=("plain",)).get_content()
    parser = AnchorParser()
    parser.feed(html)
    button_urls = [href for href in parser.hrefs if "/reset-password#" in href]
    fallback_match = re.search(r"(https?://[^\s<>]+/reset-password#token=[^\s<>]+)", plain)
    assert len(button_urls) == 2
    assert fallback_match is not None
    button_and_fallback_urls_match = all(href == fallback_match.group(1) for href in button_urls)
    assert button_and_fallback_urls_match

    harness = Path(__file__).with_name("frontend_reset_submit.js")
    extracted = subprocess.run(
        ["node", str(harness), "--test-handoff"],
        input=button_urls[0],
        text=True,
        capture_output=True,
        check=False,
    )
    assert extracted.returncode == 0
    browser_request = json.loads(extracted.stdout)
    parsed_api = urlsplit(browser_request["requestUrl"])
    assert parsed_api.path == "/auth/password-reset/confirm"
    assert browser_request["historyUrl"] == "/reset-password"
    payload_has_token = isinstance(browser_request["testRequestBody"].get("token"), str)
    assert payload_has_token

    with get_session_factory()() as db:
        token_matches_stored_hash = db.get(
            PasswordResetToken,
            hash_token(browser_request["testRequestBody"]["token"]),
        ) is not None
    assert token_matches_stored_hash

    api_response = client.post(parsed_api.path, json=browser_request["testRequestBody"])
    assert api_response.status_code == 200
    reused_response = client.post(parsed_api.path, json=browser_request["testRequestBody"])
    assert reused_response.status_code == 400
    login = fresh_client.post("/auth/login", json={
        "email": "test@example.com",
        "password": "e2e-new-password-123",
    })
    assert login.status_code == 200


def test_new_reset_request_keeps_older_links_valid_until_one_reset_succeeds(client, monkeypatch):
    sent = []

    async def capture_email(_email, reset_url):
        sent.append(reset_url)
        return True

    monkeypatch.setattr("app.auth.routes.send_password_reset", capture_email)
    for _ in range(2):
        response = client.post("/auth/password-reset/request", json={"email": "test@example.com"})
        assert response.status_code == 200
    older = parse_qs(urlsplit(sent[0]).fragment)["token"][0]
    newer = parse_qs(urlsplit(sent[1]).fragment)["token"][0]
    with get_session_factory()() as db:
        assert db.get(PasswordResetToken, hash_token(older)) is not None
        assert db.get(PasswordResetToken, hash_token(newer)) is not None
    completed = client.post("/auth/password-reset/confirm", json={
        "token": older,
        "new_password": "reset-password-roundtrip-123",
        "confirm_password": "reset-password-roundtrip-123",
    })
    assert completed.status_code == 200
    rejected_newer = client.post("/auth/password-reset/confirm", json={
        "token": newer,
        "new_password": "reset-password-roundtrip-456",
        "confirm_password": "reset-password-roundtrip-456",
    })
    assert rejected_newer.status_code == 400


def test_failed_newer_email_preserves_an_older_delivered_link(client, monkeypatch):
    sent = []
    results = iter([True, False])

    async def delivery_result(_email, reset_url):
        sent.append(reset_url)
        return next(results)

    monkeypatch.setattr("app.auth.routes.send_password_reset", delivery_result)
    for _ in range(2):
        response = client.post("/auth/password-reset/request", json={"email": "test@example.com"})
        assert response.status_code == 200
    older = parse_qs(urlsplit(sent[0]).fragment)["token"][0]
    failed_newer = parse_qs(urlsplit(sent[1]).fragment)["token"][0]
    with get_session_factory()() as db:
        assert db.get(PasswordResetToken, hash_token(older)) is not None
        assert db.get(PasswordResetToken, hash_token(failed_newer)) is None
    accepted = client.post("/auth/password-reset/confirm", json={
        "token": older,
        "new_password": "reset-password-roundtrip-789",
        "confirm_password": "reset-password-roundtrip-789",
    })
    assert accepted.status_code == 200


def test_reset_token_is_never_in_api_or_rendered_html_even_when_legacy_flag_is_true(client, monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("AUTH_EXPOSE_RESET_TOKEN", "true")
    sent = []

    async def capture(email, url):
        sent.append((email, url))
        return True

    monkeypatch.setattr("app.auth.routes.send_password_reset", capture)
    response = client.post("/auth/password-reset/request", json={"email": "test@example.com"})
    token = sent[0][1].split("token=", 1)[1]
    assert response.status_code == 200
    assert token not in response.text
    assert token not in client.get("/forgot-password").text
    assert token not in client.get("/reset-password").text


def test_email_sender_builds_html_and_plain_text_and_sends_to_account(monkeypatch):
    import asyncio
    from app.auth.mailer import send_password_reset

    monkeypatch.delenv("EMAIL_HOST", raising=False)
    monkeypatch.delenv("EMAIL_PORT", raising=False)
    monkeypatch.delenv("EMAIL_USERNAME", raising=False)
    monkeypatch.delenv("EMAIL_PASSWORD", raising=False)
    monkeypatch.delenv("EMAIL_FROM", raising=False)
    monkeypatch.setenv("SMTP_HOST", "smtp.example")
    monkeypatch.setenv("SMTP_PORT", "1025")
    monkeypatch.setenv("SMTP_USERNAME", "smtp-user")
    monkeypatch.setenv("SMTP_PASSWORD", "smtp-secret")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "security@churnguard.example")
    monkeypatch.delenv("EMAIL_PORT", raising=False)
    messages = []

    async def fake_smtp(message, **kwargs):
        messages.append((message, kwargs))

    monkeypatch.setattr("app.auth.mailer.aiosmtplib.send", fake_smtp)
    url = "https://churnguard.example/reset-password#token=secret-token"
    assert asyncio.run(send_password_reset("registered@example.com", url)) is True
    message, kwargs = messages[0]
    assert message["To"] == "registered@example.com"
    assert message.get_body(preferencelist=("plain",)).get_content().find(url) >= 0
    html = message.get_body(preferencelist=("html",)).get_content()
    assert "Reset password" in html and "expires in 30 minutes" in html
    assert "ignore this email" in html
    assert "secret-token" in html
    assert kwargs["hostname"] == "smtp.example"
    assert kwargs["port"] == 1025


def test_development_smtp_diagnostic_redacts_sensitive_exception_text(monkeypatch, caplog):
    import asyncio
    from app.auth.mailer import send_password_reset

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("EMAIL_HOST", raising=False)
    monkeypatch.delenv("EMAIL_FROM", raising=False)
    monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("SMTP_PORT", "1025")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "security@churnguard.local")
    monkeypatch.setenv("SMTP_PASSWORD", "private-smtp-password")
    monkeypatch.setenv("SMTP_USERNAME", "private-smtp-user")
    caplog.set_level("INFO", logger="app.auth.mailer")
    recipient = "private-recipient@example.com"
    reset_url = "http://localhost/reset-password#token=private-reset-token"

    async def failing_smtp(_message, **_kwargs):
        raise RuntimeError(
            f"recipient={recipient} password=private-smtp-password "
            f"username=private-smtp-user token=private-reset-token url={reset_url}"
        )

    monkeypatch.setattr("app.auth.mailer.aiosmtplib.send", failing_smtp)
    assert asyncio.run(send_password_reset(recipient, reset_url)) is False
    assert "exception=RuntimeError" in caplog.text
    assert "host=127.0.0.1 port=1025" in caplog.text
    for secret in (recipient, "private-smtp-password", "private-smtp-user", "private-reset-token", reset_url):
        assert secret not in caplog.text


def test_history_is_scoped_to_owner_and_delete_is_owner_checked(client, fresh_client):
    data = [{"prediction": "Churn", "churn_probability": .71, "risk_level": "High", "retention_recommendations": []}]
    with get_session_factory().begin() as db:
        user_b = User(email="user-b@example.com", password_hash="not-used")
        db.add(user_b)
        db.flush()
        run_b = PredictionRun(user_id=user_b.id, prediction_type="individual", row_count=1)
        db.add(run_b)
        db.flush()
        from app.auth.models import PredictionRecord
        db.add(PredictionRecord(run_id=run_b.id, prediction=data[0]["prediction"], churn_probability=data[0]["churn_probability"], risk_level=data[0]["risk_level"], recommendations=[]))
        run_b_id = str(run_b.id)

    assert client.post("/predict", json={
        "gender": "Female", "SeniorCitizen": 0, "Partner": "Yes", "Dependents": "No",
        "tenure": 12, "PhoneService": "Yes", "MultipleLines": "No", "InternetService": "DSL",
        "OnlineSecurity": "Yes", "OnlineBackup": "No", "DeviceProtection": "No", "TechSupport": "Yes",
        "StreamingTV": "No", "StreamingMovies": "No", "Contract": "Month-to-month",
        "PaperlessBilling": "Yes", "PaymentMethod": "Electronic check", "MonthlyCharges": 70.0,
        "TotalCharges": 840.0,
    }, headers={"X-CSRF-Token": client.headers["X-CSRF-Token"]}).status_code == 200

    own_history = client.get("/auth/history").json()
    assert len(own_history["items"]) == 1
    assert own_history["items"][0]["prediction_type"] == "individual"
    assert client.delete(f"/auth/history/{run_b_id}", headers={"X-CSRF-Token": client.headers["X-CSRF-Token"]}).status_code == 404
    assert client.get("/auth/history").json()["items"][0]["id"] != run_b_id
