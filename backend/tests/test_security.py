import time

from app.core import totp


def _register(client, email, pw="Belagavi2026x"):
    return client.post("/api/v1/auth/register", json={"name": "U", "email": email, "password": pw})


def test_password_policy(client):
    assert _register(client, "weak@example.com", "short1").status_code == 422
    assert _register(client, "weak@example.com", "onlyletterspassword").status_code == 422
    r = _register(client, "ravi@example.com", "ravi12345678")
    assert r.status_code == 422 and "guess" in r.json()["detail"]


def test_lockout_after_failures(client):
    _register(client, "lock@example.com")
    for _ in range(5):
        assert client.post("/api/v1/auth/login", data={"username": "lock@example.com", "password": "wrong-pass-1"}).status_code == 401
    r = client.post("/api/v1/auth/login", data={"username": "lock@example.com", "password": "Belagavi2026x"})
    assert r.status_code == 423  # locked even with the right password


def test_totp_algorithm_rfc6238():
    # RFC 6238 test vector (SHA1, secret "12345678901234567890", T=59 -> 94287082 -> last 6 digits)
    import base64

    secret = base64.b32encode(b"12345678901234567890").decode()
    assert totp.now_code(secret, at=59) == "287082"
    assert totp.verify(secret, "287082", at=59)
    assert not totp.verify(secret, "000000", at=59)


def test_mfa_enrol_and_login(client):
    _register(client, "mfa@example.com")
    tok = client.post("/api/v1/auth/login", data={"username": "mfa@example.com", "password": "Belagavi2026x"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    setup = client.post("/api/v1/auth/mfa/setup", headers=h).json()
    assert setup["otpauth_uri"].startswith("otpauth://totp/")
    assert client.post("/api/v1/auth/mfa/enable", json={"code": "000000"}, headers=h).status_code == 422
    assert client.post("/api/v1/auth/mfa/enable", json={"code": totp.now_code(setup["secret"])}, headers=h).json()["mfa_enabled"]

    r = client.post("/api/v1/auth/login", data={"username": "mfa@example.com", "password": "Belagavi2026x"})
    assert r.status_code == 401 and r.json()["detail"] == "otp_required"
    r = client.post("/api/v1/auth/login", data={"username": "mfa@example.com", "password": "Belagavi2026x",
                                               "otp": totp.now_code(setup["secret"])})
    assert r.status_code == 200


def test_password_change_revokes_old_tokens(client):
    _register(client, "pwc@example.com")
    tok = client.post("/api/v1/auth/login", data={"username": "pwc@example.com", "password": "Belagavi2026x"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    time.sleep(0.01)
    new = client.post("/api/v1/auth/change-password", json={"current_password": "Belagavi2026x", "new_password": "Hubballi2027y"},
                      headers=h).json()["access_token"]
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new}"}).status_code == 200


def test_staff_mfa_required_gate(client, admin_headers, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "require_staff_mfa", True)
    r = client.get("/api/v1/stats", headers=admin_headers)
    assert r.status_code == 403 and r.json()["detail"] == "mfa_setup_required"


def test_rate_limit_analyze(client):
    codes = [client.post("/api/v1/analyze", json={"text": "hello there friend"}).status_code for _ in range(32)]
    assert 429 in codes and codes[0] == 200


def test_security_headers_and_ops_endpoints(client):
    r = client.get("/app/")
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-request-id"]
    ready = client.get("/health/ready").json()
    assert ready["checks"]["database"] == "ok"
    assert "fsap_http_requests_total" in client.get("/metrics").text


def test_production_check_rejects_defaults():
    from app.core.config import Settings, check_production

    problems = check_production(Settings(app_env="production", database_url="sqlite:///x.db", secret_key="short"))
    assert any("SECRET_KEY" in p for p in problems)
    assert any("PostgreSQL" in p for p in problems)
