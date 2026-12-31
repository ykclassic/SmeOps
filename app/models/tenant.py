import secrets
import string
from typing import Literal

from sqlalchemy import CheckConstraint, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKey


_BUSINESS_ID_ALPHABET = string.ascii_uppercase + string.digits


def generate_business_id() -> str:
    """Generate an opaque public business identifier using cryptographic randomness."""
    suffix = "".join(secrets.choice(_BUSINESS_ID_ALPHABET) for _ in range(10))
    return f"SME-{suffix}"


class Tenant(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "tenants"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'deactivated', 'suspended', 'pending')",
            name="tenant_status_valid",
        ),
        Index("uq_tenants_business_id", "business_id", unique=True),
    )

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    business_id: Mapped[str | None] = mapped_column(
        String(14), nullable=True, default=generate_business_id
    )
    business_timezone: Mapped[str] = mapped_column(
        String(64), nullable=False, default="Africa/Lagos", server_default="Africa/Lagos"
    )
    status: Mapped[Literal["active", "deactivated", "suspended", "pending"]] = mapped_column(
        String(16), nullable=False, default="pending", server_default=text("'pending'")
    )
