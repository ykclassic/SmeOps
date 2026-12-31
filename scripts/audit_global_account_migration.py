"""Read-only preflight for safely mapping legacy users to global Accounts."""

import asyncio
import json
from collections.abc import Iterable, Mapping
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from app.core.config import get_settings

DUPLICATE_EMAIL_QUERY = text(
    """
    SELECT
        lower(btrim(email)) AS normalized_email,
        count(*) AS membership_count,
        array_agg(id ORDER BY id) AS membership_ids,
        array_agg(DISTINCT tenant_id ORDER BY tenant_id) AS tenant_ids
    FROM users
    WHERE email IS NOT NULL
      AND btrim(email) <> ''
    GROUP BY lower(btrim(email))
    HAVING count(*) > 1
    ORDER BY lower(btrim(email))
    """
)


def build_report(rows: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Build a deterministic, PII-redacted report from duplicate-email query rows."""
    duplicate_groups: list[dict[str, Any]] = []
    affected_membership_count = 0

    for row in rows:
        membership_count = int(row["membership_count"])
        membership_ids = sorted(str(value) for value in row["membership_ids"])
        tenant_ids = sorted(str(value) for value in row["tenant_ids"])
        affected_membership_count += membership_count
        duplicate_groups.append(
            {
                "membership_count": membership_count,
                "membership_ids": membership_ids,
                "tenant_ids": tenant_ids,
            }
        )

    duplicate_groups.sort(key=lambda group: tuple(group["membership_ids"]))
    return {
        "status": "blocked" if duplicate_groups else "clear",
        "duplicate_group_count": len(duplicate_groups),
        "affected_membership_count": affected_membership_count,
        "duplicate_groups": duplicate_groups,
    }


async def collect_report(connection: AsyncConnection) -> dict[str, Any]:
    """Run the duplicate scan inside a database-enforced read-only transaction."""
    await connection.execute(text("SET TRANSACTION READ ONLY"))
    result = await connection.execute(DUPLICATE_EMAIL_QUERY)
    return build_report(result.mappings().all())


async def audit_database() -> dict[str, Any]:
    engine = create_async_engine(get_settings().database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            async with connection.begin():
                return await collect_report(connection)
    finally:
        await engine.dispose()


async def main() -> int:
    report = await audit_database()
    print(json.dumps(report, indent=2, sort_keys=True))
    return 1 if report["status"] == "blocked" else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
