from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings

password_hasher = PasswordHash.recommended()
ALGORITHM = "HS256"
TokenScope = Literal["account", "workspace"]


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password, password_hash)
    except (ValueError, TypeError):
        return False


def _encode_token(payload: dict[str, Any]) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    claims = {
        **payload,
        "iss": settings.jwt_issuer,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_ttl_minutes),
    }
    return jwt.encode(
        claims,
        settings.app_secret_key.get_secret_value(),
        algorithm=ALGORITHM,
    )


def create_account_access_token(*, account_id: UUID, credential_version: int) -> str:
    return _encode_token(
        {
            "sub": str(account_id),
            "scope": "account",
            "account_id": str(account_id),
            "credential_version": credential_version,
        }
    )


def create_workspace_access_token(
    *,
    account_id: UUID,
    user_id: UUID,
    tenant_id: UUID,
    credential_version: int,
) -> str:
    return _encode_token(
        {
            "sub": str(user_id),
            "scope": "workspace",
            "account_id": str(account_id),
            "tenant_id": str(tenant_id),
            "credential_version": credential_version,
        }
    )


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    payload = jwt.decode(
        token,
        settings.app_secret_key.get_secret_value(),
        algorithms=[ALGORITHM],
        issuer=settings.jwt_issuer,
        options={
            "require": ["exp", "iat", "iss", "sub", "scope", "account_id", "credential_version"]
        },
    )
    if payload["scope"] not in {"account", "workspace"}:
        raise jwt.InvalidTokenError("Unsupported token scope")
    if payload["scope"] == "workspace" and "tenant_id" not in payload:
        raise jwt.InvalidTokenError("Workspace token is missing tenant scope")
    if payload["scope"] == "account" and "tenant_id" in payload:
        raise jwt.InvalidTokenError("Account token must not contain tenant scope")
    return payload
