import uuid
from typing import TYPE_CHECKING, Literal

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKey

if TYPE_CHECKING:
    from app.models.account import Account


class User(UUIDPrimaryKey, TimestampMixin, Base):
    """A user's membership and actor identity within one business tenant."""

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_users_tenant_id_id"),
        UniqueConstraint("tenant_id", "email", name="uq_users_tenant_email"),
        UniqueConstraint("account_id", "tenant_id", name="uq_users_account_tenant"),
        CheckConstraint(
            "role IN ('owner', 'manager', 'staff')",
            name="user_role_valid",
        ),
        CheckConstraint(
            "status IN ('active', 'disabled')",
            name="user_status_valid",
        ),
        Index("ix_users_account_id", "account_id"),
    )

    account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("accounts.id", ondelete="RESTRICT"),
        nullable=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[Literal["owner", "manager", "staff"]] = mapped_column(
        String(16), nullable=False, default="owner", server_default=text("'owner'")
    )
    status: Mapped[Literal["active", "disabled"]] = mapped_column(
        String(16), nullable=False, default="active", server_default=text("'active'")
    )

    account: Mapped["Account | None"] = relationship(
        "Account",
        back_populates="memberships",
    )
