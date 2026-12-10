"""Administrative boundaries and Telemost callback contracts."""

from unittest.mock import AsyncMock

import pytest

from app.config import BotConfig
from app.handlers.telemost import keyboard, show_access
from app.telemost_api import TelemostClient


def test_numeric_ids_override_usernames():
    config = BotConfig({"allowed_usernames": ["admin"], "allowed_user_ids": [123]})
    assert config.is_user_allowed(None, 123)
    assert not config.is_user_allowed("admin", 456)
    assert not config.is_user_allowed("admin")


def test_callback_lengths_fit_telegram():
    access_id = "a" * 32
    k = keyboard([[("Recreate", f"tm:do:recreate:{access_id}")]])
    assert len(k.inline_keyboard[0][0].callback_data.encode()) <= 64


@pytest.mark.asyncio
async def test_ready_access_sends_qr_and_link():
    message, api = AsyncMock(), AsyncMock()
    api.get.return_value = {
        "id": "a" * 32,
        "label": "Phone",
        "status": "ready",
        "link": "https://telemost.yandex.ru/j/123",
    }
    api.qr.return_value = b"png"
    await show_access(message, api, "a" * 32)
    message.answer_photo.assert_awaited_once()
    assert (
        "https://telemost.yandex.ru/j/123"
        in message.answer_photo.call_args.kwargs["caption"]
    )


@pytest.mark.asyncio
async def test_revoked_access_never_sends_qr():
    message, api = AsyncMock(), AsyncMock()
    api.get.return_value = {
        "id": "a" * 32,
        "label": "Phone",
        "status": "revoked",
        "link": None,
    }
    await show_access(message, api, "a" * 32)
    api.qr.assert_not_awaited()
    message.answer_photo.assert_not_awaited()


def test_no_arbitrary_path_in_client():
    from app.api import ApiError

    with pytest.raises(ApiError):
        TelemostClient.suffix("../keys")


@pytest.mark.asyncio
async def test_numeric_id_middleware_blocks_same_username_impostor(monkeypatch):
    from aiogram.types import Message, User, Chat
    from app.middleware import AccessMiddleware

    monkeypatch.setattr(Message, "answer", AsyncMock())
    config = BotConfig({"allowed_usernames": ["admin"], "allowed_user_ids": [123]})
    handler = AsyncMock()
    denied = Message(
        message_id=1,
        date=1,
        chat=Chat(id=456, type="private"),
        from_user=User(id=456, is_bot=False, first_name="X", username="admin"),
        text="/telemost",
    )
    await AccessMiddleware(config)(handler, denied, {})
    handler.assert_not_awaited()
    allowed = denied.model_copy(
        update={"from_user": User(id=123, is_bot=False, first_name="X")}
    )
    await AccessMiddleware(config)(handler, allowed, {})
    handler.assert_awaited_once()
