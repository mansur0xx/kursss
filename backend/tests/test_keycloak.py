import base64
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app

client = TestClient(app)


def _make_fake_kc_token(payload: dict) -> str:
    header = {"alg": "RS256", "typ": "JWT"}
    h = base64.urlsafe_b64encode(json.dumps(header).encode()).rstrip(b"=").decode()
    p = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
    s = base64.urlsafe_b64encode(b"sig").rstrip(b"=").decode()
    return f"{h}.{p}.{s}"


def test_realm_quizai_json_matches_lesson_10_requirements():
    realm_path = Path(__file__).resolve().parents[2] / "keycloak" / "realm-quizai.json"
    assert realm_path.exists()
    data = json.loads(realm_path.read_text(encoding="utf-8"))

    assert data["realm"] == "quizai"
    assert data["registrationAllowed"] is True
    assert data["registrationEmailAsUsername"] is True
    assert data["accessTokenLifespan"] == 300

    role_names = {r["name"] for r in data["roles"]["realm"]}
    assert {"student", "teacher", "admin"}.issubset(role_names)
    assert "student" in data["defaultRole"]["composites"]["realm"]

    web_client = next(c for c in data["clients"] if c["clientId"] == "quizai-web")
    assert web_client["publicClient"] is True
    assert web_client["attributes"]["pkce.code.challenge.method"] == "S256"
    assert "http://localhost:8080/*" in web_client["redirectUris"]
    assert "http://localhost:8080" in web_client["webOrigins"]

    aud_mapper = next(
        m for m in web_client["protocolMappers"] if m["protocolMapper"] == "oidc-audience-mapper"
    )
    assert aud_mapper["config"]["included.custom.audience"] == "quizai-api"
    assert aud_mapper["config"]["access.token.claim"] == "true"

    demo_emails = {u["email"] for u in data["users"]}
    assert {"teacher@demo.kz", "student@demo.kz", "admin@demo.kz"}.issubset(demo_emails)


def test_keycloak_oidc_token_syncs_user_and_checks_audience():
    now = int(time.time())
    valid_token = _make_fake_kc_token(
        {
            "sub": "kc-uuid-teacher-001",
            "iss": settings.keycloak_issuer,
            "aud": settings.KEYCLOAK_AUDIENCE,
            "exp": now + 300,
            "email": "teacher@demo.kz",
            "name": "Demo Teacher",
            "realm_access": {"roles": ["teacher"]},
        }
    )

    # Create quiz using Keycloak OIDC token -> auto-provisions teacher in PostgreSQL
    res = client.post(
        "/api/quizzes",
        headers={"Authorization": f"Bearer {valid_token}"},
        json={"title": "Keycloak OIDC Quiz", "topic": "Security"},
    )
    assert res.status_code == 201
    assert res.json()["title"] == "Keycloak OIDC Quiz"

    # Token with wrong audience -> 401
    wrong_aud_token = _make_fake_kc_token(
        {
            "sub": "kc-uuid-student-002",
            "iss": settings.keycloak_issuer,
            "aud": "other-api",
            "exp": now + 300,
            "email": "student@demo.kz",
            "realm_access": {"roles": ["student"]},
        }
    )
    res_bad = client.get(
        "/api/quizzes",
        headers={"Authorization": f"Bearer {wrong_aud_token}"},
    )
    assert res_bad.status_code == 401


def test_internal_jwks_url_used_while_iss_remains_external(monkeypatch: pytest.MonkeyPatch):
    # 1. Generate ephemeral RSA keypair (no real Keycloak needed)
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    public_jwk["kid"] = "compose-test-kid"
    public_jwk["use"] = "sig"
    public_jwk["alg"] = "RS256"

    # 2. Configure external URL vs internal Docker URL
    monkeypatch.setattr(settings, "KEYCLOAK_SERVER_URL", "http://localhost:8080/auth")
    monkeypatch.setattr(settings, "KEYCLOAK_INTERNAL_URL", "")
    assert (
        settings.keycloak_jwks_url
        == f"http://localhost:8080/auth/realms/{settings.KEYCLOAK_REALM}/protocol/openid-connect/certs"
    )

    monkeypatch.setattr(settings, "KEYCLOAK_INTERNAL_URL", "http://keycloak:8080/auth")
    expected_internal_jwks = (
        f"http://keycloak:8080/auth/realms/{settings.KEYCLOAK_REALM}/protocol/openid-connect/certs"
    )
    assert settings.keycloak_jwks_url == expected_internal_jwks
    assert settings.keycloak_issuer == f"http://localhost:8080/auth/realms/{settings.KEYCLOAK_REALM}"

    # 3. Mock httpx.get to verify JWKS is fetched ONLY from internal URL
    requested_urls: list[str] = []

    def fake_get(url: str, **kwargs) -> httpx.Response:
        requested_urls.append(url)
        return httpx.Response(
            200,
            json={"keys": [public_jwk]},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(httpx, "get", fake_get)

    now = int(time.time())
    external_iss_token = jwt.encode(
        {
            "sub": "kc-compose-user-1",
            "iss": settings.keycloak_issuer,
            "aud": settings.KEYCLOAK_AUDIENCE,
            "exp": now + 300,
            "email": "compose@demo.kz",
            "name": "Compose User",
            "realm_access": {"roles": ["teacher"]},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "compose-test-kid"},
    )

    res_ok = client.get("/api/auth/me", headers={"Authorization": f"Bearer {external_iss_token}"})
    assert res_ok.status_code == 200
    assert res_ok.json()["email"] == "compose@demo.kz"
    assert requested_urls == [expected_internal_jwks]

    # 4. Token with INTERNAL iss must be rejected (401) — iss must remain external!
    internal_iss_token = jwt.encode(
        {
            "sub": "kc-compose-user-2",
            "iss": f"http://keycloak:8080/auth/realms/{settings.KEYCLOAK_REALM}",
            "aud": settings.KEYCLOAK_AUDIENCE,
            "exp": now + 300,
            "email": "badiss@demo.kz",
            "name": "Bad Iss",
            "realm_access": {"roles": ["teacher"]},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "compose-test-kid"},
    )
    res_bad_iss = client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {internal_iss_token}"}
    )
    assert res_bad_iss.status_code == 401


def test_concurrent_first_login_does_not_fail(monkeypatch: pytest.MonkeyPatch):
    """Regression test for Bug #1 (Lesson 15): parallel GET /api/auth/me on first login."""
    from app.repositories.user_repository import UserRepository

    now = int(time.time())
    token = _make_fake_kc_token(
        {
            "sub": "kc-race-user-001",
            "iss": settings.keycloak_issuer,
            "aud": settings.KEYCLOAK_AUDIENCE,
            "exp": now + 300,
            "email": "race@demo.kz",
            "name": "Race User",
            "realm_access": {"roles": ["teacher"]},
        }
    )
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Parallel requests (simulates React StrictMode double-mount)
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(client.get, "/api/auth/me", headers=headers)
        f2 = pool.submit(client.get, "/api/auth/me", headers=headers)
        r1, r2 = f1.result(), f2.result()

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]
    assert r1.json()["email"] == "race@demo.kz"

    # 2. Deterministic IntegrityError race simulation: first lookup returns None
    # even though user already exists, forcing INSERT -> IntegrityError -> rollback -> re-fetch.
    orig_get_by_kc = UserRepository.get_by_keycloak_id
    orig_get_by_email = UserRepository.get_by_email
    kc_calls = 0
    email_calls = 0

    def flaky_get_by_kc(self, keycloak_id: str):
        nonlocal kc_calls
        kc_calls += 1
        if kc_calls == 1:
            return None
        return orig_get_by_kc(self, keycloak_id)

    def flaky_get_by_email(self, email: str):
        nonlocal email_calls
        email_calls += 1
        if email_calls == 1:
            return None
        return orig_get_by_email(self, email)

    monkeypatch.setattr(UserRepository, "get_by_keycloak_id", flaky_get_by_kc)
    monkeypatch.setattr(UserRepository, "get_by_email", flaky_get_by_email)

    r3 = client.get("/api/auth/me", headers=headers)
    assert r3.status_code == 200
    assert r3.json()["id"] == r1.json()["id"]
    assert r3.json()["email"] == "race@demo.kz"
