"""Add global accounts and nullable workspace identifiers without backfilling identities."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025_global_accounts_expand"
down_revision: str | None = "0024_outbound_lifecycle_policy"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column(
            "credential_version",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('active', 'disabled')",
            name="ck_accounts_account_status_valid",
        ),
        sa.CheckConstraint(
            "credential_version >= 0",
            name="ck_accounts_account_credential_version_nonnegative",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_accounts"),
    )
    op.create_index(
        "uq_accounts_email_lower",
        "accounts",
        [sa.text("lower(email)")],
        unique=True,
    )
    op.add_column("users", sa.Column("account_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_users_account_id_accounts",
        "users",
        "accounts",
        ["account_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_users_account_id", "users", ["account_id"])
    op.create_unique_constraint(
        "uq_users_account_tenant",
        "users",
        ["account_id", "tenant_id"],
    )
    op.add_column("tenants", sa.Column("business_id", sa.String(length=14), nullable=True))
    op.create_index(
        "uq_tenants_business_id",
        "tenants",
        ["business_id"],
        unique=True,
    )
    op.execute(
        """
        CREATE FUNCTION prevent_tenant_business_id_change() RETURNS trigger AS $
        BEGIN
            IF OLD.business_id IS NOT NULL
               AND NEW.business_id IS DISTINCT FROM OLD.business_id THEN
                RAISE EXCEPTION 'tenant business_id is immutable';
            END IF;
            RETURN NEW;
        END;
        $ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_tenants_business_id_immutable
        BEFORE UPDATE OF business_id ON tenants
        FOR EACH ROW EXECUTE FUNCTION prevent_tenant_business_id_change()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_tenants_business_id_immutable ON tenants")
    op.execute("DROP FUNCTION IF EXISTS prevent_tenant_business_id_change()")
    op.drop_index("uq_tenants_business_id", table_name="tenants")
    op.drop_column("tenants", "business_id")
    op.drop_constraint("uq_users_account_tenant", "users", type_="unique")
    op.drop_index("ix_users_account_id", table_name="users")
    op.drop_constraint("fk_users_account_id_accounts", "users", type_="foreignkey")
    op.drop_column("users", "account_id")
    op.drop_index("uq_accounts_email_lower", table_name="accounts")
    op.drop_table("accounts")
