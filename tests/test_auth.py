from datetime import timedelta
import os

import pytest
from itsdangerous import URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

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
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://churnguard.example")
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
    assert "token" not in known.text.lower()
    assert len(sent) == 1
    assert sent[0][1].startswith("https://churnguard.example/reset-password#token=")


def development_reset_token(client, monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("AUTH_EXPOSE_RESET_TOKEN", "true")
    response = client.post("/auth/password-reset/request", json={"email": "test@example.com"})
    assert response.status_code == 200
    return response.json()["development_reset_token"]


def test_password_reset_rejects_invalid_and_expired_tokens(client, monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("AUTH_EXPOSE_RESET_TOKEN", "true")
    invalid = client.post("/auth/password-reset/confirm", json={"token": "bad", "new_password": "long-safe-password-123"})
    assert invalid.status_code == 400

    token = development_reset_token(client, monkeypatch)
    with get_session_factory()() as db:
        reset = db.get(PasswordResetToken, hash_token(token))
        reset.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    expired = client.post("/auth/password-reset/confirm", json={"token": token, "new_password": "long-safe-password-123"})
    assert expired.status_code == 400


def test_password_reset_is_single_use_and_invalidates_sessions(client, fresh_client, monkeypatch):
    token = development_reset_token(client, monkeypatch)
    old_session = client.cookies.get(SESSION_COOKIE)
    updated = client.post("/auth/password-reset/confirm", json={"token": token, "new_password": "new-safe-password-456"})
    assert updated.status_code == 200
    reused = client.post("/auth/password-reset/confirm", json={"token": token, "new_password": "other-safe-password-789"})
    assert reused.status_code == 400

    fresh_client.cookies.set(SESSION_COOKIE, old_session)
    assert fresh_client.get("/auth/me").status_code == 401
    login = fresh_client.post("/auth/login", json={"email": "test@example.com", "password": "new-safe-password-456"})
    assert login.status_code == 200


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
