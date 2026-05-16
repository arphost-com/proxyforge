"""Smoke tests: app boots, healthz works, login flow round-trips."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_healthz() -> None:
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_login_logout_round_trip() -> None:
    r = client.post(
        "/api/auth/login",
        json={"email": "test-admin@example.com", "password": "test-password-123"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["is_platform_admin"] is True
    assert body["tenant_id"] is None

    r = client.get("/api/auth/me")
    assert r.status_code == 200
    assert r.json()["email"] == "test-admin@example.com"

    r = client.post("/api/auth/logout")
    assert r.status_code == 204


def test_me_unauthenticated_is_401() -> None:
    fresh = TestClient(app)
    r = fresh.get("/api/auth/me")
    assert r.status_code == 401


def test_create_tenant_and_user_renders_pwdfile() -> None:
    from pathlib import Path

    from app.config import settings

    client.post(
        "/api/auth/login",
        json={"email": "test-admin@example.com", "password": "test-password-123"},
    )

    r = client.post("/api/tenants", json={"slug": "acme", "name": "Acme Corp"})
    assert r.status_code == 201, r.text
    tenant_id = r.json()["id"]

    r = client.post(
        f"/api/tenants/{tenant_id}/socks-users",
        json={"username": "alice", "password": "correcthorsebattery"},
    )
    assert r.status_code == 201, r.text

    pwdfile = Path(settings.dante_dir) / "pwdfile"
    assert pwdfile.exists()
    text = pwdfile.read_text()
    # Usernames are globally unique now (no <tenant>__<user> namespacing).
    assert text.startswith("alice:")

    conf = Path(settings.dante_dir) / "danted.conf"
    assert conf.exists()
    assert "alice" in conf.read_text()
