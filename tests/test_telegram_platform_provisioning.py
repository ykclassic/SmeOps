from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.services import telegram_webhook


class Result:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class Session:
    def __init__(self, existing=None):
        self.existing = existing
        self.added = []
        self.committed = False

    async def execute(self, _statement):
        return Result(self.existing)

    def add(self, value):
        self.added.append(value)

    async def commit(self):
        self.committed = True


class SessionContext:
    def __init__(self, session):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, *_args):
        return False


@pytest.mark.asyncio
async def test_provisions_approved_platform_bot_and_encrypts_token(monkeypatch):
    session = Session()
    token = "123456:private-test-token"
    identity = SimpleNamespace(bot_id="9016622451", username="smeops_bot")
    monkeypatch.setattr(
        telegram_webhook,
        "get_settings",
        lambda: SimpleNamespace(telegram_platform_bot_token=SimpleNamespace(
            get_secret_value=lambda: token
        )),
    )
    monkeypatch.setattr(telegram_webhook, "get_bot_identity", _async_value(identity))
    monkeypatch.setattr(telegram_webhook, "encrypt_telegram_secret", lambda value: f"encrypted:{value}")
    monkeypatch.setattr(
        telegram_webhook,
        "platform_webhook_secret",
        lambda bot_id: f"webhook:{bot_id}",
    )
    monkeypatch.setattr(
        telegram_webhook,
        "hash_telegram_webhook_secret",
        lambda value: f"hash:{value}",
    )
    monkeypatch.setattr(
        telegram_webhook,
        "AsyncSessionFactory",
        lambda: SessionContext(session),
    )

    assert await telegram_webhook.provision_platform_bot_from_environment() is True

    assert session.committed is True
    assert len(session.added) == 1
    bot = session.added[0]
    assert bot.singleton_key == "platform"
    assert bot.bot_id == "9016622451"
    assert bot.bot_username == "smeops_bot"
    assert bot.bot_token_encrypted == f"encrypted:{token}"
    assert bot.webhook_secret_hash == "hash:webhook:9016622451"
    assert bot.status == "active"


@pytest.mark.asyncio
async def test_updates_existing_approved_platform_bot_idempotently(monkeypatch):
    existing = SimpleNamespace(
        id=uuid4(),
        bot_id="9016622451",
        bot_username="old_username",
        bot_token_encrypted="old_ciphertext",
        webhook_secret_hash="old_hash",
        status="disabled",
    )
    session = Session(existing=existing)
    identity = SimpleNamespace(bot_id="9016622451", username="smeops_bot")
    monkeypatch.setattr(
        telegram_webhook,
        "get_settings",
        lambda: SimpleNamespace(telegram_platform_bot_token=SimpleNamespace(
            get_secret_value=lambda: "123456:private-test-token"
        )),
    )
    monkeypatch.setattr(telegram_webhook, "get_bot_identity", _async_value(identity))
    monkeypatch.setattr(telegram_webhook, "encrypt_telegram_secret", lambda value: "new_ciphertext")
    monkeypatch.setattr(telegram_webhook, "platform_webhook_secret", lambda bot_id: "webhook")
    monkeypatch.setattr(telegram_webhook, "hash_telegram_webhook_secret", lambda value: "new_hash")
    monkeypatch.setattr(
        telegram_webhook,
        "AsyncSessionFactory",
        lambda: SessionContext(session),
    )

    assert await telegram_webhook.provision_platform_bot_from_environment() is True

    assert session.committed is True
    assert session.added == []
    assert existing.bot_username == "smeops_bot"
    assert existing.bot_token_encrypted == "new_ciphertext"
    assert existing.webhook_secret_hash == "new_hash"
    assert existing.status == "active"


@pytest.mark.asyncio
async def test_rejects_unexpected_bot_identity_without_database_write(monkeypatch):
    session = Session()
    identity = SimpleNamespace(bot_id="123", username="not_smeops")
    monkeypatch.setattr(
        telegram_webhook,
        "get_settings",
        lambda: SimpleNamespace(telegram_platform_bot_token=SimpleNamespace(
            get_secret_value=lambda: "123456:private-test-token"
        )),
    )
    monkeypatch.setattr(telegram_webhook, "get_bot_identity", _async_value(identity))
    monkeypatch.setattr(
        telegram_webhook,
        "AsyncSessionFactory",
        lambda: SessionContext(session),
    )

    assert await telegram_webhook.provision_platform_bot_from_environment() is False
    assert session.added == []
    assert session.committed is False


@pytest.mark.asyncio
async def test_skips_provisioning_when_no_token_is_configured(monkeypatch):
    monkeypatch.setattr(
        telegram_webhook,
        "get_settings",
        lambda: SimpleNamespace(telegram_platform_bot_token=None),
    )

    assert await telegram_webhook.provision_platform_bot_from_environment() is False


def _async_value(value):
    async def _return(*_args, **_kwargs):
        return value

    return _return
