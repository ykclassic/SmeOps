from types import SimpleNamespace

import pytest

from app.main import app


@pytest.mark.asyncio
async def test_staging_lifespan_reconciles_webhook_without_starting_worker(monkeypatch):
    events = []

    async def fake_reconcile():
        events.append("reconciled")

    async def fake_dispose():
        events.append("disposed")

    monkeypatch.setattr("app.main.settings.app_env", "staging")
    monkeypatch.setattr(
        "app.main.reconcile_platform_webhook_on_startup",
        fake_reconcile,
    )
    monkeypatch.setattr(
        "app.main.engine",
        SimpleNamespace(dispose=fake_dispose),
    )

    async with app.router.lifespan_context(app):
        assert events == ["reconciled"]

    assert events == ["reconciled", "disposed"]


@pytest.mark.asyncio
async def test_test_environment_skips_webhook_reconciliation(monkeypatch):
    events = []

    async def fake_reconcile():
        events.append("reconciled")

    async def fake_dispose():
        events.append("disposed")

    monkeypatch.setattr("app.main.settings.app_env", "test")
    monkeypatch.setattr(
        "app.main.reconcile_platform_webhook_on_startup",
        fake_reconcile,
    )
    monkeypatch.setattr(
        "app.main.engine",
        SimpleNamespace(dispose=fake_dispose),
    )

    async with app.router.lifespan_context(app):
        assert events == []

    assert events == ["disposed"]
