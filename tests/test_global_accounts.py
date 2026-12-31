import re
import uuid

import pytest
from sqlalchemy import UniqueConstraint

import app.models as models
from app.db.base import Base
from app.models.account import Account
from app.models.tenant import Tenant
from app.models.user import User


def test_account_is_registered_in_model_metadata() -> None:
    assert models.Account is Account
    assert Account.__tablename__ == "accounts"
    assert Account.__table__ in Base.metadata.tables.values()


def test_account_has_global_identity_and_security_state() -> None:
    columns = Account.__table__.columns

    assert {"id", "email", "password_hash", "status", "credential_version"} <= set(columns.keys())
    assert columns["email"].nullable is False
    assert columns["password_hash"].nullable is False
    assert columns["credential_version"].nullable is False


def test_account_email_has_database_enforced_case_insensitive_uniqueness() -> None:
    indexes = tuple(Account.__table__.indexes)
    assert any(
        index.unique and "lower" in str(index.expressions[0]).lower()
        for index in indexes
    ), "Account email needs a unique lower(email) database index"


def test_account_status_is_constrained_to_supported_values() -> None:
    checks = " ".join(str(constraint.sqltext) for constraint in Account.__table__.constraints if hasattr(constraint, "sqltext"))
    assert "active" in checks
    assert "disabled" in checks


def test_user_remains_membership_and_account_id_is_expand_nullable() -> None:
    assert User.__tablename__ == "users"
    assert User.__table__.columns["account_id"].nullable is True
    assert User.__table__.columns["id"].primary_key is True
    assert User.__table__.columns["tenant_id"].nullable is False


def test_one_account_has_at_most_one_membership_per_tenant() -> None:
    constraints = [
        constraint
        for constraint in User.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    ]
    assert any(
        {column.name for column in constraint.columns} == {"account_id", "tenant_id"}
        for constraint in constraints
    )


def test_account_and_membership_relationships_are_bidirectional() -> None:
    account = Account(
        email="owner@example.com",
        password_hash="hashed-password",
        status="active",
        credential_version=0,
    )
    membership = User(
        tenant_id=uuid.uuid4(),
        email="legacy-owner@example.com",
        password_hash="legacy-hash",
        role="owner",
        status="active",
    )

    account.memberships.append(membership)

    assert membership.account is account
    assert membership in account.memberships


def test_tenant_business_id_is_generated_in_expected_format() -> None:
    tenant = Tenant(name="Northstar Services", slug="northstar-services")

    assert re.fullmatch(r"SME-[A-Z0-9]{10}", tenant.business_id or "")
    assert tenant.business_id is not None


def test_tenant_business_id_is_unique_at_database_level() -> None:
    constraints = [
        constraint
        for constraint in Tenant.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    ]
    indexes = tuple(Tenant.__table__.indexes)

    assert any("business_id" in {column.name for column in item.columns} for item in constraints) or any(
        item.unique and any(column.name == "business_id" for column in item.columns)
        for item in indexes
    )
