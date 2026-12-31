import asyncio
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, event, func, select
from sqlalchemy.orm import Session

from app.api.dependencies import DbSession, get_current_user
from app.core.security import create_workspace_access_token, hash_password
from app.db.session import AsyncSessionFactory
from app.main import app
from app.models import Account, AuditEvent, Tenant, User

PASSWORD = "Correct-Horse-Battery-42"


def _register_owner(client: TestClient) -> tuple[str, str, str]:
    email = f"adm009-{uuid4().hex[:16]}@example.com"
    response = client.post(
        "/auth/register",
        json={
            "business_name": "ADM-009 API test",
            "email": email,
            "password": PASSWORD,
            "business_timezone": "Africa/Lagos",
        },
    )
    assert response.status_code == 201
    account_token = response.json()["access_token"]
    workspaces = client.get("/auth/workspaces", headers=_headers(account_token))
    assert workspaces.status_code == 200
    tenant_id = workspaces.json()[0]["tenant_id"]
    selected = client.post(
        "/auth/select-workspace",
        headers=_headers(account_token),
        json={"tenant_id": tenant_id},
    )
    assert selected.status_code == 200
    token = selected.json()["access_token"]
    identity = client.get("/auth/me", headers=_headers(token))
    assert identity.status_code == 200
    return token, tenant_id, identity.json()["id"]

