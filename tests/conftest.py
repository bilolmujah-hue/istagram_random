import hashlib
import hmac
import json
import os
import time
from typing import Any
from urllib.parse import urlencode

os.environ.update(
    DATABASE_URL=os.environ.get("TEST_DATABASE_URL", "postgresql://postgres@127.0.0.1:54329/ir_test"),
    BOT_TOKEN="123456:TEST-TOKEN", WEBHOOK_SECRET="test-webhook-secret-123", ADMIN_IDS="1", PROVIDER="mock",
    MOCK_DELAY="0.05", WEBAPP_URL="http://test", MAX_COMMENTS="5000", DAILY_LIMIT_PER_USER="5",
    DAILY_LIMIT_GLOBAL="100", APIFY_TOKEN="", ENVIRONMENT="test",
)

import pytest
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.base import BaseSession
from aiogram.types import Chat, Message
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.db import Session, engine
from app.main import app
from app.models import Base
from app.services import draws, ratelimit

TOKEN = "123456:TEST-TOKEN"


def init_data(user_id: int, token: str = TOKEN, age: int = 0, **extra: Any) -> str:
    data = {
        "auth_date": str(int(time.time()) - age), "query_id": "q",
        "user": json.dumps({"id": user_id, "first_name": f"User{user_id}", "username": f"user{user_id}"}), **extra,
    }
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    data["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(data)


def auth(user_id: int) -> dict[str, str]:
    return {"Authorization": f"tma {init_data(user_id)}"}


class FakeSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.calls: list[Any] = []
        self.error: Exception | None = None

    async def close(self) -> None: ...

    async def make_request(self, bot: Bot, method: Any, timeout: int | None = None) -> Any:  # noqa: ASYNC109
        self.calls.append(method)
        if self.error:
            raise self.error
        if "Message" in str(method.__returning__):
            return Message(message_id=1, date=0, chat=Chat(id=1, type="private"))
        return True

    async def stream_content(self, *a: Any, **k: Any):  # pragma: no cover
        yield b""

    def texts(self, chat_id: int) -> list[str]:
        return [getattr(c, "text", None) or getattr(c, "caption", "") for c in self.calls
                if getattr(c, "chat_id", None) == chat_id]


@pytest.fixture(scope="session")
async def _schema():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield


@pytest.fixture
async def client(_schema):
    async with Session() as s:
        tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
        await s.execute(text(f"TRUNCATE {tables} CASCADE"))
        await s.commit()
    draws._cache.clear()
    ratelimit._hits.clear()
    async with app.router.lifespan_context(app):
        telegram = app.state.telegram
        await telegram.bot.session.close()
        session = FakeSession()
        telegram.bot = Bot(TOKEN, session=session, default=DefaultBotProperties(parse_mode="HTML"))
        telegram.view_grace = 0.05
        app.state.sent = session
        jobs = app.state.jobs
        jobs.provider.poll_interval = 0.02
        jobs.start_retry_delay = jobs.lookup_delay = 0.01
        jobs.start_grace = 0.05
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            yield c


@pytest.fixture
def analyze(client):
    async def run(code: str, user_id: int = 10, wait: bool = True) -> dict[str, Any]:
        r = await client.post("/api/analyses", json={"url": f"https://www.instagram.com/reel/{code}/"},
                              headers=auth(user_id))
        assert r.status_code == 200, r.text
        data = r.json()
        if wait:
            for task in list(app.state.jobs._tasks.values()):
                await task
            data = (await client.get(f"/api/analyses/{data['id']}", headers=auth(user_id))).json()
        return data

    return run
