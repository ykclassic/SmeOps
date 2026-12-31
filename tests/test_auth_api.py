from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_account_registration_login_and_multi_business_workspace_selection() -> None:
    email = f"owner-{uuid4().hex[:12]}@example.com"
    password = "Correct-Horse-Battery-42"

    with TestClient(app) as client:
        registration = client.post(
            "/auth/register",
            json={
                "business_name": "Northstar Services",
                "email": email.upper(),
                "password": password,
                "business_timezone": "Africa/Lagos",
            },
        )
        assert registration.status_code == 201
        account_token = registration.json()["access_token"]
        assert registration.json()["scope"] == "account"

        # An account token is intentionally not accepted by tenant-scoped APIs.
        assert client.get("/auth/me", headers=_headers(account_token)).status_code == 401
        assert client.get("/services", headers=_headers(account_token)).status_code == 401

        first_workspace = client.get(
            "/auth/workspaces",
            headers=_headers(account_token),
        )
        assert first_workspace.status_code == 200
        assert len(first_workspace.json()) == 1
        first = first_workspace.json()[0]
        assert first["business_name"] == "Northstar Services"
        assert first["role"] == "owner"
        assert first["business_id"].startswith("SME-")

        first_selection = client.post(
            "/auth/select-workspace",
            headers=_headers(account_token),
            json={"tenant_id": first["tenant_id"]},
        )
        assert first_selection.status_code == 200
        assert first_selection.json()["scope"] == "workspace"
        first_workspace_token = first_selection.json()["access_token"]
        identity = client.get("/auth/me", headers=_headers(first_workspace_token))
        assert identity.status_code == 200
        assert identity.json()["email"] == email.casefold()
        assert identity.json()["role"] == "owner"

        second_creation = client.post(
            "/auth/workspaces",
            headers=_headers(account_token),
            json={
                "business_name": "Northstar Retail",
                "business_timezone": "Africa/Lagos",
            },
        )
        assert second_creation.status_code == 201
        second = second_creation.json()
        assert second["business_name"] == "Northstar Retail"
        assert second["role"] == "owner"
        assert second["business_id"] != first["business_id"]

        workspaces = client.get("/auth/workspaces", headers=_headers(account_token))
        assert workspaces.status_code == 200
        assert {row["tenant_id"] for row in workspaces.json()} == {
            first["tenant_id"],
            second["tenant_id"],
        }

        second_selection = client.post(
            "/auth/select-workspace",
            headers=_headers(account_token),
            json={"tenant_id": second["tenant_id"]},
        )
        assert second_selection.status_code == 200
        second_identity = client.get(
            "/auth/me",
            headers=_headers(second_selection.json()["access_token"]),
        )
        assert second_identity.status_code == 200
        assert second_identity.json()["tenant_id"] == second["tenant_id"]

        login = client.post(
            "/auth/login",
            json={"email": email, "password": password},
        )
        assert login.status_code == 200
        assert login.json()["scope"] == "account"
        assert client.get(
            "/auth/workspaces",
            headers=_headers(login.json()["access_token"]),
        ).status_code == 200

        invalid_login = client.post(
            "/auth/login",
            json={"email": email, "password": "wrong-password"},
        )
        assert invalid_login.status_code == 401


def test_registration_enforces_global_case_insensitive_email_uniqueness() -> None:
    email = f"unique-{uuid4().hex[:12]}@example.com"
    with TestClient(app) as client:
        first = client.post(
            "/auth/register",
            json={
                "business_name": "First Business",
                "email": email,
                "password": "Correct-Horse-Battery-42",
            },
        )
        duplicate = client.post(
            "/auth/register",
            json={
                "business_name": "Second Business",
                "email": email.upper(),
                "password": "Another-Correct-Horse-43",
            },
        )

    assert first.status_code == 201
    assert duplicate.status_code == 409


def test_registration_rejects_legacy_tenant_slug_input() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/auth/register",
            json={
                "business_name": "No Slug Business",
                "tenant_slug": f"legacy-{uuid4().hex[:8]}",
                "email": f"noslug-{uuid4().hex[:8]}@example.com",
                "password": "Correct-Horse-Battery-42",
            },
        )
    assert response.status_code == 422


def test_account_token_cannot_select_another_accounts_workspace() -> None:
    with TestClient(app) as client:
        first = client.post(
            "/auth/register",
            json={
                "business_name": "Account One Business",
                "email": f"one-{uuid4().hex[:10]}@example.com",
                "password": "Correct-Horse-Battery-42",
            },
        )
        second = client.post(
            "/auth/register",
            json={
                "business_name": "Account Two Business",
                "email": f"two-{uuid4().hex[:10]}@example.com",
                "password": "Correct-Horse-Battery-42",
            },
        )
        first_token = first.json()["access_token"]
        second_workspace = client.get(
            "/auth/workspaces",
            headers=_headers(second.json()["access_token"]),
        ).json()[0]
        denied = client.post(
            "/auth/select-workspace",
            headers=_headers(first_token),
            json={"tenant_id": second_workspace["tenant_id"]},
        )

    assert first.status_code == 201
    assert second.status_code == 201
    assert denied.status_code == 404


def test_me_rejects_missing_credentials() -> None:
    with TestClient(app) as client:
        response = client.get("/auth/me")
    assert response.status_code == 401
