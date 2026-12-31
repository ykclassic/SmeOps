from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token
from app.db.session import get_db_session
from app.models import Account, Tenant, User

bearer_scheme = HTTPBearer(auto_error=False)
DbSession = Annotated[AsyncSession, Depends(get_db_session)]


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def _decode_identity(
    credentials: HTTPAuthorizationCredentials | None,
) -> dict:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized()
    try:
        return decode_access_token(credentials.credentials)
    except (jwt.InvalidTokenError, ValueError, TypeError, KeyError):
        raise _unauthorized() from None


async def get_current_account(
    session: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> Account:
    claims = await _decode_identity(credentials)
    if claims["scope"] != "account":
        raise _unauthorized()
    try:
        account_id = UUID(claims["account_id"])
        subject_id = UUID(claims["sub"])
        credential_version = int(claims["credential_version"])
    except (ValueError, TypeError):
        raise _unauthorized() from None
    if subject_id != account_id:
        raise _unauthorized()
    account = await session.scalar(
        select(Account).where(
            Account.id == account_id,
            Account.status == "active",
            Account.credential_version == credential_version,
        )
    )
    if account is None:
        raise _unauthorized()
    return account


async def _get_workspace_user(
    session: AsyncSession,
    credentials: HTTPAuthorizationCredentials | None,
    *,
    allowed_tenant_statuses: tuple[str, ...],
    require_owner: bool = False,
) -> User:
    claims = await _decode_identity(credentials)
    if claims["scope"] != "workspace":
        raise _unauthorized()
    try:
        account_id = UUID(claims["account_id"])
        user_id = UUID(claims["sub"])
        tenant_id = UUID(claims["tenant_id"])
        credential_version = int(claims["credential_version"])
    except (ValueError, TypeError, KeyError):
        raise _unauthorized() from None

    result = await session.execute(
        select(User)
        .join(Account, Account.id == User.account_id)
        .join(Tenant, Tenant.id == User.tenant_id)
        .where(
            User.id == user_id,
            User.tenant_id == tenant_id,
            User.account_id == account_id,
            User.status == "active",
            Account.status == "active",
            Account.credential_version == credential_version,
            Tenant.status.in_(allowed_tenant_statuses),
            *([User.role == "owner"] if require_owner else []),
        )
    )
    user = result.scalar_one_or_none()
    if user is None:
        raise _unauthorized()
    return user


async def get_current_user(
    session: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> User:
    return await _get_workspace_user(
        session,
        credentials,
        allowed_tenant_statuses=("active",),
    )


async def get_lifecycle_owner(
    session: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> User:
    """Allow active owners of active/deactivated tenants for lifecycle endpoints only."""
    return await _get_workspace_user(
        session,
        credentials,
        allowed_tenant_statuses=("active", "deactivated"),
        require_owner=True,
    )


CurrentAccount = Annotated[Account, Depends(get_current_account)]
CurrentUser = Annotated[User, Depends(get_current_user)]
LifecycleOwner = Annotated[User, Depends(get_lifecycle_owner)]


def require_roles(*allowed_roles: str):
    async def role_dependency(user: CurrentUser) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return user

    return role_dependency
