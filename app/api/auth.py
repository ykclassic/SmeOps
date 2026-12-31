from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import CurrentAccount, CurrentUser, DbSession
from app.core.security import create_account_access_token, create_workspace_access_token
from app.models import Tenant, User
from app.schemas.auth import (
    CurrentUserResponse,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    WorkspaceCreateRequest,
    WorkspaceResponse,
    WorkspaceSelectRequest,
)
from app.services.account_auth import (
    authenticate_account,
    create_account_workspace,
    list_account_workspaces,
    register_account_and_first_workspace,
)
from app.services.auth_rate_limit import (
    AuthRateLimitExceeded,
    clear_auth_attempts,
    consume_auth_attempt,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


def _rate_limit_error(exc: AuthRateLimitExceeded, action: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=f"Too many {action} attempts. Try again later.",
        headers={"Retry-After": str(exc.retry_after)},
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, session: DbSession) -> TokenResponse:
    email = str(payload.email).strip().casefold()
    try:
        await consume_auth_attempt(session, scope="register", identifier=email)
    except AuthRateLimitExceeded as exc:
        raise _rate_limit_error(exc, "registration") from exc

    try:
        registered = await register_account_and_first_workspace(
            session,
            business_name=payload.business_name,
            email=email,
            password=payload.password.get_secret_value(),
            business_timezone=payload.business_timezone,
        )
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        # Do not disclose whether an email is already registered.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with these registration details already exists",
        ) from exc

    await clear_auth_attempts(session, scope="register", identifier=email)
    token = create_account_access_token(
        account_id=registered.account.id,
        credential_version=registered.account.credential_version,
    )
    return TokenResponse(access_token=token, scope="account")


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, session: DbSession) -> TokenResponse:
    email = str(payload.email).strip().casefold()
    try:
        await consume_auth_attempt(session, scope="login", identifier=email)
    except AuthRateLimitExceeded as exc:
        raise _rate_limit_error(exc, "login") from exc

    account = await authenticate_account(
        session,
        email=email,
        password=payload.password.get_secret_value(),
    )
    if account is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    await clear_auth_attempts(session, scope="login", identifier=email)
    token = create_account_access_token(
        account_id=account.id,
        credential_version=account.credential_version,
    )
    return TokenResponse(access_token=token, scope="account")


@router.get("/workspaces", response_model=list[WorkspaceResponse])
async def workspaces(
    session: DbSession,
    account: CurrentAccount,
) -> list[WorkspaceResponse]:
    memberships = await list_account_workspaces(session, account_id=account.id)
    return [
        WorkspaceResponse(
            tenant_id=str(tenant.id),
            business_id=tenant.business_id,
            business_name=tenant.name,
            status=tenant.status,
            role=membership.role,
        )
        for tenant, membership in memberships
    ]


@router.post("/workspaces", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    payload: WorkspaceCreateRequest,
    session: DbSession,
    account: CurrentAccount,
) -> WorkspaceResponse:
    identifier = str(account.id)
    try:
        await consume_auth_attempt(
            session,
            scope="workspace-create",
            identifier=identifier,
        )
    except AuthRateLimitExceeded as exc:
        raise _rate_limit_error(exc, "workspace creation") from exc

    try:
        tenant, membership = await create_account_workspace(
            session,
            account=account,
            business_name=payload.business_name,
            business_timezone=payload.business_timezone,
        )
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Workspace could not be created. Try again.",
        ) from exc

    await clear_auth_attempts(
        session,
        scope="workspace-create",
        identifier=identifier,
    )
    return WorkspaceResponse(
        tenant_id=str(tenant.id),
        business_id=tenant.business_id,
        business_name=tenant.name,
        status=tenant.status,
        role=membership.role,
    )


@router.post("/select-workspace", response_model=TokenResponse)
async def select_workspace(
    payload: WorkspaceSelectRequest,
    session: DbSession,
    account: CurrentAccount,
) -> TokenResponse:
    try:
        tenant_id = UUID(payload.tenant_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Workspace was not found") from None

    result = await session.execute(
        select(User, Tenant)
        .join(Tenant, Tenant.id == User.tenant_id)
        .where(
            User.account_id == account.id,
            User.tenant_id == tenant_id,
            User.status == "active",
            Tenant.status.in_(("active", "deactivated")),
        )
    )
    membership, tenant = result.one_or_none() or (None, None)
    if membership is None or tenant is None:
        raise HTTPException(status_code=404, detail="Workspace was not found")

    # Deactivated workspaces are selectable only by an active owner so the
    # restricted lifecycle reactivation endpoints remain reachable. Ordinary
    # business routes still reject the resulting workspace token.
    if tenant.status == "deactivated" and membership.role != "owner":
        raise HTTPException(status_code=403, detail="Workspace access is unavailable")

    token = create_workspace_access_token(
        account_id=account.id,
        user_id=membership.id,
        tenant_id=tenant.id,
        credential_version=account.credential_version,
    )
    return TokenResponse(access_token=token, scope="workspace")


@router.get("/me", response_model=CurrentUserResponse)
async def me(session: DbSession, user: CurrentUser) -> CurrentUserResponse:
    tenant = await session.scalar(select(Tenant).where(Tenant.id == user.tenant_id))
    if tenant is None:
        raise HTTPException(status_code=401, detail="Workspace access is unavailable")
    return CurrentUserResponse(
        id=str(user.id),
        tenant_id=str(user.tenant_id),
        business_id=tenant.business_id,
        business_name=tenant.name,
        email=user.email,
        role=user.role,
    )
