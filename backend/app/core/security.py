from typing import Annotated, Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.keycloak import verify_keycloak_token

security_bearer = HTTPBearer()


class AuthenticatedUser:
    def __init__(self, sub: str, email: str, roles: list[str], raw_token: dict[str, Any]):
        self.id = sub
        self.email = email
        self.roles = roles
        self.raw_token = raw_token

    def has_role(self, role: str) -> bool:
        return role in self.roles


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(security_bearer)]
) -> AuthenticatedUser:
    """
    Keycloak JWT токенін RS256, iss (сыртқы URL), aud, exp бойынша тексеру.
    JWKS ішкі адрестен (KEYCLOAK_INTERNAL_URL) жүктеледі.
    """
    payload = verify_keycloak_token(credentials.credentials)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Жарамсыз немесе мерзімі өткен токен",
        )

    user_id = str(payload.get("sub", ""))
    email = str(payload.get("email", ""))
    realm_access = payload.get("realm_access", {})
    roles: list[str] = realm_access.get("roles", []) if isinstance(realm_access, dict) else []

    return AuthenticatedUser(sub=user_id, email=email, roles=roles, raw_token=payload)


def require_roles(allowed_roles: list[str]):
    """
    Рөлге негізделген қолжетімділікті тексеру dependency (RBAC: student, teacher, admin).
    """
    async def role_checker(
        current_user: Annotated[AuthenticatedUser, Depends(get_current_user)]
    ) -> AuthenticatedUser:
        if not any(role in current_user.roles for role in allowed_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Бұл әрекетке рұқсат жоқ. Қажетті рөлдер: {allowed_roles}"
            )
        return current_user

    return role_checker

