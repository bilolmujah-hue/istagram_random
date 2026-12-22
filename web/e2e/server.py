"""E2E uchun server: toza baza, migratsiya, mock provider. Telegram'ga hech narsa yuborilmaydi."""

import asyncio
import os
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
os.environ.update(
    DATABASE_URL=os.environ.get("E2E_DATABASE_URL", "postgresql://postgres@127.0.0.1:54329/ir_e2e"),
    BOT_TOKEN="123456:TEST-TOKEN", WEBHOOK_SECRET="test-webhook-secret-123", ADMIN_IDS="1", PROVIDER="mock",
    MOCK_DELAY="1.6", WEBAPP_URL="http://127.0.0.1:8123", APIFY_TOKEN="", ENVIRONMENT="test", DAILY_LIMIT_PER_USER="5", DAILY_LIMIT_GLOBAL="100",
    TARGET_USERS="1000", MAX_PAID_COMMENTS="1500",
)


async def reset() -> None:
    from sqlalchemy import text

    from app.db import engine

    async with engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
    await engine.dispose()


asyncio.run(reset())

import uvicorn
from alembic import command
from alembic.config import Config

command.upgrade(Config("alembic.ini"), "head")

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties

import app.bot
from app.providers import mock
from tests.conftest import FakeSession  # env'ni o'zgartiradi, sozlamalar esa allaqachon o'qilgan

os.environ["DATABASE_URL"] = "postgresql://postgres@127.0.0.1:54329/ir_e2e"


def fake_bot(token: str, default: DefaultBotProperties) -> Bot:
    return Bot(token, session=FakeSession(), default=default)


app.bot.Bot = fake_bot
plain = mock.generate


def with_avatars(shortcode: str):
    """Rasmlarni Playwright beradi (helpers.ts); har uchinchi odam rasmsiz."""
    return [
        replace(c, avatar_url=f"https://mock.cdninstagram.com/{c.username}.jpg" if int(c.owner_id) % 3 else None)
        for c in plain(shortcode)
    ]


mock.generate = with_avatars
from app.main import app as application

uvicorn.run(application, host="127.0.0.1", port=8123, log_level="warning")
