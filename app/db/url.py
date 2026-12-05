"""Database URL helpers shared by the application and Alembic."""

from sqlalchemy.engine import URL, make_url


def normalize_asyncpg_url(database_url: str | URL) -> URL:
    """Translate the libpq sslmode URL option to asyncpg's ssl option.

    SQLAlchemy's asyncpg dialect forwards URL query parameters as keyword
    arguments to asyncpg.connect. asyncpg accepts ssl (including PostgreSQL
    SSL mode strings), but not sslmode as a keyword argument.
    """
    url = make_url(database_url)
    query = dict(url.query)
    sslmode = query.pop("sslmode", None)

    if sslmode is not None:
        if not isinstance(sslmode, str):
            raise ValueError("DATABASE_URL must contain only one sslmode value")

        configured_ssl = query.get("ssl")
        if configured_ssl is not None and configured_ssl != sslmode:
            raise ValueError(
                "DATABASE_URL cannot specify conflicting 'ssl' and 'sslmode' values"
            )

        query["ssl"] = sslmode

    return url.set(query=query)
