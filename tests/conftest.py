import os

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("AUTH_SECRET_KEY", "test-only-auth-secret-key-change-me-32-bytes")
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("AUTH_EXPOSE_RESET_TOKEN", "false")

import pytest
from fastapi.testclient import TestClient

from app.auth.database import engine_for_url, get_session_factory
from app.auth.models import Base, User
from app.auth.security import hash_password
from app.main import app


@pytest.fixture(autouse=True)
def isolated_database():
    engine = engine_for_url(os.environ["DATABASE_URL"])
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture
def fresh_client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        factory = get_session_factory()
        with factory.begin() as db:
            db.add(User(email="test@example.com", password_hash=hash_password("correct-horse-battery-staple")))
        response = test_client.post("/auth/login", json={
            "email": "TEST@example.com",
            "password": "correct-horse-battery-staple",
        })
        assert response.status_code == 200
        test_client.headers.update({"X-CSRF-Token": response.json()["csrf_token"]})
        yield test_client
