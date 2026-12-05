import pytest
from sqlalchemy.engine import make_url

from app.core.config import Settings


@pytest.mark.parametrize(
    ("input_url", "expected_driver"),
    [
        (
            "postgres://user:password@db.example.com/smeops",
            "postgresql+psycopg",
        ),
        (
            "postgresql://user:password@db.example.com/smeops",
            "postgresql+psycopg",
        ),
        (
            "postgresql+asyncpg://user:password@db.example.com/smeops",
            "postgresql+psycopg",
        ),
        (
            "postgresql+psycopg://user:password@db.example.com/smeops",
            "postgresql+psycopg",
        ),
    ],
)
def test_database_url_uses_psycopg_async_driver(
    input_url: str,
    expected_driver: str,
) -> None:
    settings = Settings(database_url=input_url)

    assert make_url(settings.database_url).drivername == expected_driver


def test_database_url_preserves_neon_libpq_security_options() -> None:
    settings = Settings(
        database_url=(
            "postgresql://user:password@db.example.com/smeops"
            "?sslmode=require&channel_binding=require"
        )
    )
    parsed = make_url(settings.database_url)

    assert parsed.drivername == "postgresql+psycopg"
    assert parsed.query["sslmode"] == "require"
    assert parsed.query["channel_binding"] == "require"


def test_database_url_preserves_other_query_parameters() -> None:
    settings = Settings(
        database_url=(
            "postgresql://user:password@db.example.com/smeops"
            "?sslmode=require&channel_binding=require&application_name=smeops"
        )
    )

    assert make_url(settings.database_url).query == {
        "sslmode": "require",
        "channel_binding": "require",
        "application_name": "smeops",
    }
