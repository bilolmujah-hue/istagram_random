import hashlib
import hmac
import json
import time
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from urllib.parse import parse_qsl

from fastapi import Depends, Header
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_session
from app.errors import AppError
from app.models import User

MAX_AGE = 24 * 3600


def verify_init_data(init_data: str, bot_token: str, max_age: int = MAX_AGE) -> dict[str, Any]:
    try:
        pairs = parse_qsl(init_data, strict_parsing=True, keep_blank_values=True)
    except ValueError as exc:
        raise AppError("auth") from exc
    data = dict(pairs)
    if len(data) != len(pairs):
        raise AppError("auth")
    received = data.pop("hash", "")
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected.encode(), received.encode()):
        raise AppError("auth")
    try:
        age = time.time() - int(data["auth_date"])
        user = json.loads(data["user"])
        user["id"] = int(user["id"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AppError("auth") from exc
    if age > max_age or age < -60:
        raise AppError("auth")
    return user


async def upsert_user(session: AsyncSession, user_id: int, username: str | None, first_name: str) -> User:
    user = await session.get(User, user_id)
    now = datetime.now(UTC)
    username, first_name = (username or None), (first_name or "")[:128]
    stale = user is None or user.last_seen_at < now - timedelta(minutes=1)
    if user is None or stale or user.username != username or user.first_name != first_name:
        values = {"username": username, "first_name": first_name, "last_seen_at": now}
        await session.execute(
            insert(User).values(id=user_id, **values).on_conflict_do_update(index_elements=["id"], set_=values)
        )
        await session.commit()
        user = await session.get(User, user_id, populate_existing=True)
    assert user is not None
    if user.is_blocked:
        raise AppError("blocked")
    return user


async def current_user(
    authorization: Annotated[str, Header()] = "", session: AsyncSession = Depends(get_session)
) -> User:
    settings = get_settings()
    if not settings.bot_token:
        raise AppError("bot_missing")
    scheme, _, init_data = authorization.partition(" ")
    if scheme.lower() != "tma" or not init_data:
        raise AppError("auth")
    tg = verify_init_data(init_data, settings.bot_token)
    return await upsert_user(session, tg["id"], tg.get("username"), str(tg.get("first_name", "")))


async def admin_user(user: User = Depends(current_user)) -> User:
    if user.id not in get_settings().admins:
        raise AppError("forbidden")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
AdminUser = Annotated[User, Depends(admin_user)]
DbSession = Annotated[AsyncSession, Depends(get_session)]
