import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.errors import AppError
from app.links import PostLink
from app.models import ACTIVE, Analysis, Run, User
from app.services.limits import check_limits, get_limits

_SUBMIT_LOCK = 7_301_001


async def submit(
    session: AsyncSession, user: User, link: PostLink, source: str = "app", refresh: bool = False
) -> tuple[Analysis, bool]:
    """Tahlil ochadi. Ikkinchi qiymat: yangi pullik run yaratildimi."""
    # Limit va "bitta post - bitta run" tekshiruvi poygaga tushmasligi uchun navbat
    await session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _SUBMIT_LOCK})
    run = await session.scalar(select(Run).where(Run.shortcode == link.shortcode, Run.status.in_(ACTIVE)))
    limits = await get_limits(session)
    if run is None and not refresh:
        fresh = datetime.now(UTC) - timedelta(minutes=get_settings().cache_minutes)
        run = await session.scalar(
            select(Run)
            .where(
                Run.shortcode == link.shortcode,
                Run.status == "done",
                Run.finished_at >= fresh,
                Run.comments_deleted_at.is_(None),
                Run.method.is_not(None),
                or_(Run.target_users >= limits["target_users"], Run.unique_authors < Run.target_users),
            )
            .order_by(Run.finished_at.desc())
            .limit(1)
        )
    created = run is None
    if run is None:
        await check_limits(session, user, limits)
        run = Run(
            id=uuid.uuid4(), shortcode=link.shortcode, url=link.url, requested_by=user.id,
            target_users=limits["target_users"], max_comments=limits["max_paid_comments"], owner_username=link.owner,
        )
        session.add(run)
        await session.flush()
    elif link.owner and not run.owner_username:
        run.owner_username = link.owner
    now = datetime.now(UTC)
    analysis_id = await session.scalar(
        insert(Analysis)
        .values(id=uuid.uuid4(), user_id=user.id, run_id=run.id, source=source, created_at=now)
        .on_conflict_do_update(index_elements=["user_id", "run_id"], set_={"created_at": now})
        .returning(Analysis.id)
    )
    await session.commit()
    analysis = await session.get(Analysis, analysis_id, populate_existing=True)
    assert analysis is not None
    return analysis, created


async def get_owned(session: AsyncSession, user: User, analysis_id: uuid.UUID) -> Analysis:
    analysis = await session.get(Analysis, analysis_id)
    if analysis is None or analysis.user_id != user.id:
        raise AppError("not_found")  # begonaga "bor, lekin sizniki emas" deb aytilmaydi
    return analysis


async def get_ready(session: AsyncSession, user: User, analysis_id: uuid.UUID) -> Analysis:
    analysis = await get_owned(session, user, analysis_id)
    if analysis.run.status == "failed":
        raise AppError(analysis.run.error_code or "internal")
    if analysis.run.status != "done":
        raise AppError("not_ready")
    if analysis.run.comments_deleted_at:
        raise AppError("expired")
    return analysis
