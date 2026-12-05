import pytest
from sqlalchemy.engine import make_url

from app.db.url import normalize_asyncpg_url


@pytest.mark.parametrize(
    "sslmode",
    ["disable", "allow", "prefer", "require", "verify-ca", "verify-full"],
)
def test_normalize_asyncpg_url_maps_sslmode_to_ssl(sslmode: str) -> None:
    normalized = normalize_asyncpg_url(
        f"postgresql+asyncpg://user:password@db.example.com/smeops"
        f"?sslmode={sslmode}&application_name=smeops"
    )

    assert normalized.query["ssl"] == sslmode
    assert "sslmode" not in normalized.query
    assert normalized.query["application_name"] == "smeops"


def test_normalize_asyncpg_url_preserves_urls_without_sslmode() -> None:
    original = make_url(
        "postgresql+asyncpg://user:password@localhost/smeops?application_name=smeops"
    )

    assert normalize_asyncpg_url(original) == original


def test_normalize_asyncpg_url_accepts_matching_ssl_and_sslmode() -> None:
    normalized = normalize_asyncpg_url(
        "postgresql+asyncpg://user:password@db.example.com/smeops"
        "?ssl=require&sslmode=require"
    )

    assert normalized.query["ssl"] == "require"
    assert "sslmode" not in normalized.query


def test_normalize_asyncpg_url_rejects_conflicting_ssl_options() -> None:
    with pytest.raises(ValueError, match="conflicting"):
        normalize_asyncpg_url(
            "postgresql+asyncpg://user:password@db.example.com/smeops"
            "?ssl=disable&sslmode=require"
        )


def test_normalize_asyncpg_url_rejects_repeated_sslmode_values() -> None:
    with pytest.raises(ValueError, match="only one sslmode"):
        normalize_asyncpg_url(
            "postgresql+asyncpg://user:password@db.example.com/smeops"
            "?sslmode=require&sslmode=verify-full"
        )
