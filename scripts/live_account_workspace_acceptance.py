from __future__ import annotations

import os
import sys
import uuid
from typing import Any

import httpx

BASE_URL = "https://smeops-global-accounts-staging.onrender.com"
PASSWORD = "E2E-Only-Strong-Password-2027!"
RUN_TAG = f"e2e-{os.getenv('GITHUB_RUN_ID', 'manual')}-{uuid.uuid4().hex[:12]}"
EMAIL_ONE = f"smeops-{RUN_TAG}-one@example.com"
EMAIL_TWO = f"smeops-{RUN_TAG}-two@example.com"


def call(
    client: httpx.Client,
    method: str,
    path: str,
    *,
    token: str | None = None,
    payload: dict[str, Any] | None = None,
    expected: int = 200,
) -> Any:
    headers = {"Authorization": f"Bearer {token}"} if token else None
    try:
        response = client.request(method, path, headers=headers, json=payload)
    except httpx.HTTPError as exc:
        raise AssertionError(
            f"{method} {path}: transport failure ({type(exc).__name__})"
        ) from exc

    if response.status_code != expected:
        # Include validation locations/messages, but never echo submitted values,
        # authorization headers, tokens, or response bodies wholesale.
        detail = "response detail unavailable"
        try:
            body = response.json()
            raw_detail = body.get("detail") if isinstance(body, dict) else None
            if isinstance(raw_detail, list):
                safe_items = []
                for item in raw_detail[:8]:
                    if isinstance(item, dict):
                        location = ".".join(str(part) for part in item.get("loc", []))
                        message = str(item.get("msg", "validation error"))[:120]
                        safe_items.append(f"{location}: {message}")
                detail = "; ".join(safe_items) or "validation failed"
            elif isinstance(raw_detail, str):
                detail = raw_detail[:160]
        except ValueError:
            pass
        raise AssertionError(
            f"{method} {path}: expected HTTP {expected}, received "
            f"{response.status_code}; {detail}"
        )
    return response.json() if response.content else None


def register(client: httpx.Client, email: str, name: str) -> str:
    result = call(
        client,
        "POST",
        "/auth/register",
        expected=201,
        payload={
            "business_name": name,
            "email": email.upper(),
            "password": PASSWORD,
            "business_timezone": "Africa/Lagos",
        },
    )
    assert result["scope"] == "account"
    assert result["access_token"]
    return result["access_token"]


def main() -> int:
    with httpx.Client(base_url=BASE_URL, timeout=25.0, follow_redirects=False) as client:
        for path in ("/health/live", "/health/ready", "/health/worker"):
            health = call(client, "GET", path)
            assert isinstance(health, dict)

        account_token = register(client, EMAIL_ONE, f"SmeOps E2E {RUN_TAG} A")
        initial = call(client, "GET", "/auth/workspaces", token=account_token)
        assert len(initial) == 1
        first = initial[0]
        assert first["role"] == "owner"
        assert first["business_id"].startswith("SME-")

        call(client, "GET", "/auth/me", token=account_token, expected=401)
        call(client, "GET", "/services", token=account_token, expected=401)
        call(
            client,
            "POST",
            "/auth/register",
            expected=409,
            payload={
                "business_name": f"SmeOps E2E duplicate {RUN_TAG}",
                "email": EMAIL_ONE.swapcase(),
                "password": PASSWORD,
            },
        )

        other_token = register(client, EMAIL_TWO, f"SmeOps E2E {RUN_TAG} B")
        other = call(client, "GET", "/auth/workspaces", token=other_token)[0]
        call(
            client,
            "POST",
            "/auth/select-workspace",
            token=account_token,
            expected=404,
            payload={"tenant_id": other["tenant_id"]},
        )

        selected = call(
            client,
            "POST",
            "/auth/select-workspace",
            token=account_token,
            payload={"tenant_id": first["tenant_id"]},
        )
        assert selected["scope"] == "workspace"
        first_workspace_token = selected["access_token"]
        identity = call(client, "GET", "/auth/me", token=first_workspace_token)
        assert identity["tenant_id"] == first["tenant_id"]
        assert identity["email"] == EMAIL_ONE

        second = call(
            client,
            "POST",
            "/auth/workspaces",
            token=account_token,
            expected=201,
            payload={
                "business_name": f"SmeOps E2E {RUN_TAG} C",
                "business_timezone": "Africa/Lagos",
            },
        )
        workspaces = call(client, "GET", "/auth/workspaces", token=account_token)
        assert {item["tenant_id"] for item in workspaces} == {
            first["tenant_id"],
            second["tenant_id"],
        }

        switched = call(
            client,
            "POST",
            "/auth/select-workspace",
            token=account_token,
            payload={"tenant_id": second["tenant_id"]},
        )
        assert switched["scope"] == "workspace"
        switched_identity = call(
            client, "GET", "/auth/me", token=switched["access_token"]
        )
        assert switched_identity["tenant_id"] == second["tenant_id"]
        first_identity_again = call(
            client, "GET", "/auth/me", token=first_workspace_token
        )
        assert first_identity_again["tenant_id"] == first["tenant_id"]

        login = call(
            client,
            "POST",
            "/auth/login",
            payload={"email": EMAIL_ONE, "password": PASSWORD},
        )
        assert login["scope"] == "account"
        assert len(
            call(client, "GET", "/auth/workspaces", token=login["access_token"])
        ) == 2
        call(
            client,
            "POST",
            "/auth/login",
            expected=401,
            payload={"email": EMAIL_ONE, "password": "incorrect-password"},
        )
        call(client, "GET", "/auth/workspaces", token="invalid-token", expected=401)

    print("PASS: staging health, readiness and worker endpoints")
    print("PASS: atomic account registration and initial owner workspace")
    print("PASS: case-insensitive global email uniqueness")
    print("PASS: account-token isolation from tenant APIs")
    print("PASS: cross-account workspace selection denied")
    print("PASS: workspace creation, selection and switching")
    print("PASS: existing workspace token remains tenant-scoped")
    print("PASS: account login, invalid password and invalid token rejection")
    print("NOTE: uniquely tagged E2E accounts/workspaces remain in isolated staging for audit.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"FAIL: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
