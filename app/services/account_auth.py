import re
import uuid
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password, verify_password
from app.models import Account, Tenant, User


@dataclass(frozen=True, slots=True)
class RegisteredAccount:
    account: Account
    tenant: Tenant
    membership: User


def _internal_tenant_slug(business_name: str) -> str:
    """Create a non-user-facing unique tenant slug for legacy internal references."""
    base = re.sub(r"[^a-z0-9]+", "-", business_name.casefold()).strip("-")
    base = (base or "business")[:60].strip("-") or "business"
    return f"{base}-{uuid.uuid4().hex[:12]}"


async def register_account_and_first_workspace(
    session: AsyncSession,
    *,
    business_name: str,
    email: str,
    password: str,
    business_timezone: str,
) -> RegisteredAccount:
    """Stage account, first tenant, and owner membership in one DB transaction.

    The caller owns commit/rollback. A single commit makes all three records
    visible atomically; a uniqueness or FK failure rolls back the entire set.
    """
    normalized_email = email.strip().casefold()
    account = Account(
        id=uuid.uuid4(),
        email=normalized_email,
        password_hash=hash_password(password),
        status="active",
        credential_version=0,
    )
    tenant = Tenant(
        id=uuid.uuid4(),
        name=business_name,
        slug=_internal_tenant_slug(business_name),
        business_timezone=business_timezone,
        status="active",
    )
    membership = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        account_id=account.id,
        email=normalized_email,
        password_hash=account.password_hash,
        role="owner",
        status="active",
    )
    session.add_all([account, tenant, membership])
    await session.flush()
    return RegisteredAccount(account=account, tenant=tenant, membership=membership)


async def authenticate_account(
    session: AsyncSession,
    *,
    email: str,
    password: str,
) -> Account | None:
    normalized_email = email.strip().casefold()
    account = await session.scalar(
        select(Account).where(Account.email == normalized_email)
    )
    if (
        account is None
        or account.status != "active"
        or not verify_password(password, account.password_hash)
    ):
        return None
    return account


async def list_account_workspaces(
    session: AsyncSession,
    *,
    account_id: UUID,
) -> list[tuple[Tenant, User]]:
    result = await session.execute(
        select(Tenant, User)
        .join(User, User.tenant_id == Tenant.id)
        .where(
            User.account_id == account_id,
            User.status == "active",
            Tenant.status.in_(("active", "deactivated")),
        )
        .order_by(Tenant.name.asc(), Tenant.id.asc())
    )
    return list(result.all())


async def create_account_workspace(
    session: AsyncSession,
    *,
    account: Account,
    business_name: str,
    business_timezone: str,
) -> tuple[Tenant, User]:
    """Stage a new tenant and owner membership for an authenticated account."""
    tenant = Tenant(
        id=uuid.uuid4(),
        name=business_name,
        slug=_internal_tenant_slug(business_name),
        business_timezone=business_timezone,
        status="active",
    )
    membership = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        account_id=account.id,
        email=account.email,
        password_hash=account.password_hash,
        role="owner",
        status="active",
    )
    session.add_all([tenant, membership])
    await session.flush()
    return tenant, membership
