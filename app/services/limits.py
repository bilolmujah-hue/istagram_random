from datetime import UTC, datetime, timedelta, timezone

from sqlalchemy import and_, func, not_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import APIFY_MAX_COMMENTS, get_settings
from app.errors import AppError
from app.models import AppSetting, Run, User

TASHKENT = timezone(timedelta(hours=5))
BOUNDS = {
    "target_users": (1, APIFY_MAX_COMMENTS),
    "max_paid_comments": (1, APIFY_MAX_COMMENTS),
    "daily_limit_per_user": (0, 1000),
    "daily_limit_global": (0, 100_000),
}


def day_start() -> datetime:
    return datetime.now(TASHKENT).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)


async def get_limits(session: AsyncSession) -> dict[str, int]:
    """Env - boshlang'ich qiymat, admin panelda o'zgartirilgani ustun."""
    settings = get_settings()
    saved = {s.key: s.value for s in await session.scalars(select(AppSetting))}
    return {key: saved.get(key, getattr(settings, key)) for key in BOUNDS}


async def set_limits(session: AsyncSession, values: dict[str, int]) -> None:
    for key, value in values.items():
        low, high = BOUNDS[key]
        if not low <= value <= high:
            raise AppError("bad_request", f"Qiymat {low} va {high} orasida bo‘lsin.")
        await session.execute(
            insert(AppSetting).values(key=key, value=value)
            .on_conflict_do_update(index_elements=["key"], set_={"value": value})
        )
    await session.commit()


# Pul yechilmagan muvaffaqiyatsiz urinish limitdan yechilmaydi
_free_failure = and_(Run.status == "failed", Run.cost_usd == 0)


async def used_today(session: AsyncSession, user_id: int | None = None) -> tuple[int, int]:
    """(limitga kiradigan, jami) run'lar soni."""
    query = select(func.count().filter(not_(_free_failure)), func.count()).select_from(Run)
    query = query.where(Run.created_at >= day_start())
    if user_id is not None:
        query = query.where(Run.requested_by == user_id)
    charged, total = (await session.execute(query)).one()
    return charged, total


async def check_limits(session: AsyncSession, user: User, limits: dict[str, int]) -> None:
    personal = user.daily_limit if user.daily_limit is not None else limits["daily_limit_per_user"]
    charged, total = await used_today(session, user.id)
    # Bepul xatolar ham cheksiz emas: xizmatni bombardimon qilishdan himoya
    if charged >= personal or total >= personal * 4 + 5:
        raise AppError("user_limit")
    if (await used_today(session))[0] >= limits["daily_limit_global"]:
        raise AppError("global_limit")
