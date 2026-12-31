from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest

from app.core.config import get_settings
from app.core.security import (
    create_account_access_token,
    create_workspace_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_password_hash_is_not_plaintext_and_verifies() -> None:
    password = "Correct-Horse-Battery-42"
    password_hash = hash_password(password)

    assert password_hash != password
    assert verify_password(password, password_hash)
    assert not verify_password("incorrect-password", password_hash)


def test_account_access_token_round_trip_has_account_scope_only() -> None:
    account_id = uuid4()
    token = create_account_access_token(account_id=account_id, credential_version=4)

    claims = decode_access_token(token)

    assert claims["scope"] == "account"
    assert claims["sub"] == str(account_id)
    assert claims["account_id"] == str(account_id)
    assert claims["credential_version"] == 4
    assert "tenant_id" not in claims


def test_workspace_access_token_round_trip_is_bound_to_membership_and_tenant() -> None:
    account_id = uuid4()
    user_id = uuid4()
    tenant_id = uuid4()
    token = create_workspace_access_token(
        account_id=account_id,
        user_id=user_id,
        tenant_id=tenant_id,
        credential_version=2,
    )

    claims = decode_access_token(token)

    assert claims["scope"] == "workspace"
    assert claims["sub"] == str(user_id)
    assert claims["account_id"] == str(account_id)
    assert claims["tenant_id"] == str(tenant_id)
    assert claims["credential_version"] == 2


def test_legacy_unscoped_tenant_token_is_rejected() -> None:
    settings = get_settings()
    now = datetime.now(UTC)
    legacy_token = jwt.encode(
        {
            "sub": str(uuid4()),
            "tenant_id": str(uuid4()),
            "iss": settings.jwt_issuer,
            "iat": now,
            "exp": now + timedelta(minutes=5),
        },
        settings.app_secret_key.get_secret_value(),
        algorithm="HS256",
    )

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(legacy_token)


def test_access_token_rejects_tampering() -> None:
    token = create_account_access_token(
        account_id=uuid4(),
        credential_version=0,
    )
    tampered = f"{token[:-1]}{'a' if token[-1] != 'a' else 'b'}"

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(tampered)
