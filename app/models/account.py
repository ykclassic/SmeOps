from typing import TYPE_CHECKING, Literal

from sqlalchemy import CheckConstraint, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKey

if TYPE_CHECKING:
    from app.models.user import User


class Account(UUIDPrimaryKey, TimestampMixin, Base):
    """Global login identity; business-specific authorization stays on User memberships."""

    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'disabled')",
            name="account_status_valid",
        ),
        CheckConstraint(
            "credential_version >= 0",
            name="account_credential_version_nonnegative",
        ),
        Index(
            "uq_accounts_email_lower",
            func.lower(text("email")),
            unique=True,
        ),
    )

    email: Mapped[str] = mapped_column(String(254), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[Literal["active", "disabled"]] = mapped_column(
        String(16), nullable=False, default="active", server_default=text("'active'")
    )
    credential_version: Mapped[int] = mapped_column(
        nullable=False, default=0, server_default=text("0")
    )

    memberships: Mapped[list["User"]] = relationship(
        "User",
        back_populates="account",
        passive_deletes="all",
    )
