import base64
import json
import time
from typing import Any

import httpx
import jwt

from app.core.config import settings


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def _decode_jwt_unverified(token: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
    parts = token.split(".")
    if len(parts) != 3:
        return None
    try:
        header = json.loads(_b64url_decode(parts[0]).decode("utf-8"))
        payload = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
        if not isinstance(header, dict) or not isinstance(payload, dict):
            return None
        return header, payload
    except (ValueError, UnicodeDecodeError):
        return None


def extract_role(payload: dict[str, Any]) -> str:
    realm_roles = payload.get("realm_access", {}).get("roles", [])
    if not isinstance(realm_roles, list):
        return "student"
    for priority_role in ("admin", "teacher", "student"):
        if priority_role in realm_roles:
            return priority_role
    return "student"


def _audience_matches(payload: dict[str, Any], expected_aud: str) -> bool:
    aud = payload.get("aud")
    if isinstance(aud, str):
        return aud == expected_aud
    if isinstance(aud, list):
        return expected_aud in aud
    return False


def _allowed_issuers() -> set[str]:
    return {
        settings.keycloak_issuer,
        settings.keycloak_issuer.replace("localhost", "127.0.0.1"),
        settings.keycloak_issuer.replace("127.0.0.1", "localhost"),
    }


def _fetch_jwk_by_kid(kid: str) -> dict[str, Any] | None:
    resp = httpx.get(settings.keycloak_jwks_url, timeout=3.0)
    resp.raise_for_status()
    keys = resp.json().get("keys", [])
    for key in keys:
        if isinstance(key, dict) and key.get("kid") == kid:
            return key
    return None


def verify_keycloak_token(token: str) -> dict[str, Any] | None:
    decoded = _decode_jwt_unverified(token)
    if decoded is None:
        return None
    header, payload = decoded

    # Тек RS256 рұқсат етіледі (HS256 және басқа алгоритмдерге тыйым салынған)
    if header.get("alg") != "RS256":
        return None

    # iss әрдайым сыртқы KEYCLOAK_SERVER_URL бойынша тексеріледі
    iss = payload.get("iss")
    allowed = _allowed_issuers()
    if iss not in allowed:
        return None

    if not _audience_matches(payload, settings.KEYCLOAK_AUDIENCE):
        return None

    exp = payload.get("exp")
    if not isinstance(exp, int) or exp < int(time.time()):
        return None

    sub = payload.get("sub")
    if not isinstance(sub, str) or not sub:
        return None

    # kid болса — JWKS-ті ішкі адрестен (KEYCLOAK_INTERNAL_URL) жүктеп, RS256 қолтаңбасын тексереміз
    kid = header.get("kid")
    if kid:
        try:
            jwk_dict = _fetch_jwk_by_kid(str(kid))
            if jwk_dict is None:
                return None
            public_key = jwt.PyJWK.from_dict(jwk_dict).key
            verified = jwt.decode(
                token,
                public_key,
                algorithms=["RS256"],
                audience=settings.KEYCLOAK_AUDIENCE,
                issuer=list(allowed),
                options={"require": ["exp", "sub", "iss", "aud"]},
            )
            return dict(verified)
        except (httpx.HTTPError, jwt.PyJWTError, ValueError, KeyError):
            return None

    return payload
