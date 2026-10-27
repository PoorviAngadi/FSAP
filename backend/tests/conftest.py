import os
import tempfile

import pytest

_tmp = tempfile.mkdtemp(prefix="fsap-test-")
os.environ.update({
    # Set TEST_DATABASE_URL to run against PostgreSQL + pgvector instead of SQLite
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_tmp}/test.db"),
    "EVIDENCE_DIR": f"{_tmp}/evidence",
    "PROCESS_INLINE": "true",
    "STORAGE_BACKEND": "local",
    "BOOTSTRAP_ADMIN_EMAIL": "admin@test.local",
    "BOOTSTRAP_ADMIN_PASSWORD": "AdminPass123",
    "TELEGRAM_BOT_TOKEN": "",
    "SMTP_HOST": "",
})


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def admin_headers(client):
    r = client.post("/api/v1/auth/login", data={"username": "admin@test.local", "password": "AdminPass123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def db():
    from app.db import SessionLocal

    with SessionLocal() as s:
        yield s


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    from app.core import ratelimit

    ratelimit.memory.reset()
    yield
