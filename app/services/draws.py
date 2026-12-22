import uuid
from collections import OrderedDict

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.models import Analysis, Comment, Draw, User
from app.services.selection import Entry, Filters, count_people, pick, snapshot, top_liked

_cache: OrderedDict[uuid.UUID, list[Entry]] = OrderedDict()
_CACHE_SIZE = 8


async def load_entries(session: AsyncSession, run_id: uuid.UUID) -> list[Entry]:
    """Tugagan run o'zgarmaydi, shuning uchun jonli hisob uchun xotirada ushlanadi."""
    if run_id in _cache:
        _cache.move_to_end(run_id)
        return _cache[run_id]
    rows = await session.execute(
        select(Comment.comment_id, Comment.username, Comment.text, Comment.likes, Comment.posted_at,
               Comment.avatar_url, Comment.is_verified, Comment.owner_id)
        .where(Comment.run_id == run_id)
    )
    entries = [Entry(*row) for row in rows]
    _cache[run_id] = entries
    while len(_cache) > _CACHE_SIZE:
        _cache.popitem(last=False)
    return entries


def forget_entries(run_ids: list[uuid.UUID]) -> None:
    for run_id in run_ids:
        _cache.pop(run_id, None)


def mode_filters(mode: str, filters: Filters) -> Filters:
    if mode == "zero_likes":
        return filters.model_copy(update={"min_likes": 0, "max_likes": 0})
    return filters.model_copy(update={"max_likes": None})


async def create_draw(
    session: AsyncSession, user: User, analysis: Analysis, mode: str, filters: Filters, again: bool
) -> Draw:
    run = analysis.run
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"draw:{user.id}:{run.shortcode}"}
    )
    history = list(await session.scalars(
        select(Draw).where(Draw.user_id == user.id, Draw.shortcode == run.shortcode, Draw.mode == mode)
        .order_by(Draw.attempt)
    ))
    entries = await load_entries(session, run.id)
    common = {
        "user_id": user.id, "analysis_id": analysis.id, "shortcode": run.shortcode, "post_url": run.url,
        "mode": mode, "attempt": (history[-1].attempt if history else 0) + 1,
        "loaded_count": run.loaded_count, "comments_count": run.comments_count, "is_newest": run.is_newest,
        "people": run.unique_authors if run.method else None, "method": run.method, "days": run.days,
    }
    if mode == "top_likes":
        # Natija aniq hisob, tasodif emas: bir tahlil uchun bitta yozuv yetadi
        if same := next((d for d in history if d.analysis_id == analysis.id), None):
            return same
        ranked, tie = top_liked(entries)
        if not ranked or ranked[0].likes == 0:
            raise AppError("no_participants", "Tanlovdagi odamlarning birorta kommenti layk olmagan.")
        draw = Draw(
            **common, filters={}, participants=count_people(entries), eligible_comments=len(entries),
            winners=[snapshot(ranked[0])], reserves=[], is_tie=tie,
        )
    else:
        filters = mode_filters(mode, filters)
        previous = (
            {w[k] for d in history for w in [*d.winners, *d.reserves] for k in ("username", "owner_id") if w.get(k)} if again else set()
        )
        outcome = pick(entries, filters, previous)
        draw = Draw(
            **common, filters=filters.model_dump(), excluded_previous=again,
            participants=outcome.participants, eligible_comments=outcome.eligible_comments,
            winners=[snapshot(e) for e in outcome.winners], reserves=[snapshot(e) for e in outcome.reserves],
        )
    session.add(draw)
    await session.commit()
    await session.refresh(draw)
    return draw


async def total_attempts(session: AsyncSession, draw: Draw) -> int:
    return await session.scalar(
        select(func.count()).select_from(Draw).where(
            Draw.user_id == draw.user_id, Draw.shortcode == draw.shortcode, Draw.mode == draw.mode
        )
    ) or 0
