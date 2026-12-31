from types import SimpleNamespace
from uuid import UUID


from scripts.audit_global_account_migration import (
    DUPLICATE_EMAIL_QUERY,
    build_report,
    collect_report,
)


def test_preflight_detects_case_and_whitespace_normalized_email_collisions() -> None:
    rows = [
        {
            "normalized_email": "owner@example.com",
            "membership_count": 2,
            "membership_ids": [
                UUID("00000000-0000-0000-0000-000000000002"),
                UUID("00000000-0000-0000-0000-000000000001"),
            ],
            "tenant_ids": [UUID("00000000-0000-0000-0000-000000000010")],
        }
    ]

    report = build_report(rows)

    assert report["status"] == "blocked"
    assert report["duplicate_group_count"] == 1
    assert report["affected_membership_count"] == 2
    assert report["duplicate_groups"][0]["membership_ids"] == [
        "00000000-0000-0000-0000-000000000001",
        "00000000-0000-0000-0000-000000000002",
    ]


def test_preflight_reports_clear_for_unique_email_dataset() -> None:
    report = build_report([])

    assert report == {
        "status": "clear",
        "duplicate_group_count": 0,
        "affected_membership_count": 0,
        "duplicate_groups": [],
    }


def test_preflight_handles_empty_dataset() -> None:
    assert build_report([])["duplicate_groups"] == []


def test_preflight_output_redacts_email_and_credential_values() -> None:
    report = build_report(
        [
            {
                "normalized_email": "private-owner@example.com",
                "membership_count": 2,
                "membership_ids": [UUID("00000000-0000-0000-0000-000000000001")],
                "tenant_ids": [UUID("00000000-0000-0000-0000-000000000010")],
            }
        ]
    )
    rendered = str(report)

    assert "private-owner@example.com" not in rendered
    assert "password_hash" not in rendered
    assert "legacy-password-value" not in rendered


class FakeResult:
    def mappings(self):
        return self

    def all(self):
        return []


class FakeConnection:
    def __init__(self) -> None:
        self.statements: list[str] = []

    async def execute(self, statement):
        self.statements.append(str(statement))
        return FakeResult()


async def test_preflight_uses_read_only_transaction_and_select_only_query() -> None:
    connection = FakeConnection()

    await collect_report(connection)

    assert connection.statements[0].strip().upper() == "SET TRANSACTION READ ONLY"
    assert connection.statements[1].lstrip().upper().startswith("SELECT")
    assert all(
        not statement.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE", "ALTER", "DROP"))
        for statement in connection.statements
    )


def test_preflight_query_normalizes_case_and_surrounding_whitespace() -> None:
    query = str(DUPLICATE_EMAIL_QUERY).lower()

    assert "lower(btrim(email))" in query
    assert "having count(*) > 1" in query
