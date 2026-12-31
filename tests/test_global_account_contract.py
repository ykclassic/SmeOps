from uuid import uuid4

import app.models as models
from app.schemas.auth import LoginRequest, RegisterRequest
from app.models.tenant import Tenant


def test_account_model_is_registered_for_global_identity() -> None:
    assert hasattr(models, "Account"), "global Account model is not registered"


def test_tenant_exposes_server_generated_business_id() -> None:
    assert hasattr(Tenant, "business_id"), "Tenant has no public Business ID column"


def test_registration_does_not_require_or_accept_tenant_slug() -> None:
    payload = RegisterRequest.model_validate(
        {
            "business_name": "Northstar Services",
            "email": "owner@example.com",
            "password": "Correct-Horse-Battery-42",
            "business_timezone": "Africa/Lagos",
        }
    )

    assert payload.business_name == "Northstar Services"
    assert not hasattr(payload, "tenant_slug")


def test_login_uses_email_and_password_without_business_selector() -> None:
    payload = LoginRequest.model_validate(
        {
            "email": "owner@example.com",
            "password": "Correct-Horse-Battery-42",
        }
    )

    assert str(payload.email) == "owner@example.com"
    assert not hasattr(payload, "tenant_slug")
