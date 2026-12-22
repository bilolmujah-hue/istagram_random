from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, or_, select

from app.auth import AdminUser, DbSession
from app.config import get_settings
from app.errors import ERRORS, AppError
from app.models import Draw, Run, User
from app.schemas import AdminErrorOut, AdminOut, AdminUserOut, LimitsIn, UserPatch
from app.services.limits import day_start, get_limits, set_limits

router = APIRouter(prefix="/api/admin")


@router.get("", response_model=AdminOut)
async def overview(admin: AdminUser, session: DbSession) -> AdminOut:
    today = day_start()
    users_total, users_today = (await session.execute(
        select(func.count(), func.count().filter(User.last_seen_at >= today)).select_from(User)
    )).one()
    runs, failed, comments, cost_today = (await session.execute(
        select(func.count(), func.count().filter(Run.status == "failed"),
               func.coalesce(func.sum(Run.loaded_count), 0), func.coalesce(func.sum(Run.cost_usd), 0))
        .where(Run.created_at >= today)
    )).one()
    cost_month = await session.scalar(
        select(func.coalesce(func.sum(Run.cost_usd), 0)).where(Run.created_at >= today - timedelta(days=29))
    )
    draws = await session.scalar(select(func.count()).select_from(Draw).where(Draw.created_at >= today))
    errors = await session.scalars(
        select(Run).where(Run.status == "failed").order_by(Run.created_at.desc()).limit(20)
    )
    return AdminOut(
        users_total=users_total, users_today=users_today, runs_today=runs, failed_today=failed,
        comments_today=comments, draws_today=draws or 0, cost_today=cost_today, cost_month=cost_month or 0,
        limits=LimitsIn(**await get_limits(session)),
        errors=[
            AdminErrorOut(
                code=r.error_code or "internal", title=ERRORS[r.error_code or "internal"].title,
                detail=r.error_detail or "", url=r.url, created_at=r.created_at,
            )
            for r in errors
        ],
    )


@router.put("/limits", response_model=LimitsIn)
async def update_limits(body: LimitsIn, admin: AdminUser, session: DbSession) -> LimitsIn:
    await set_limits(session, body.model_dump())
    return LimitsIn(**await get_limits(session))


def _users_query():
    runs = (
        select(Run.requested_by, func.count().label("total"),
               func.count().filter(Run.created_at >= day_start()).label("today"))
        .group_by(Run.requested_by).subquery()
    )
    return select(User, func.coalesce(runs.c.total, 0), func.coalesce(runs.c.today, 0)).outerjoin(
        runs, runs.c.requested_by == User.id
    )


def _user_out(user: User, total: int, today: int) -> AdminUserOut:
    return AdminUserOut(
        id=user.id, username=user.username, first_name=user.first_name, is_blocked=user.is_blocked,
        daily_limit=user.daily_limit, runs_total=total, runs_today=today, last_seen_at=user.last_seen_at,
    )


@router.get("/users", response_model=list[AdminUserOut])
async def list_users(
    admin: AdminUser, session: DbSession, q: Annotated[str, Query(max_length=64)] = "",
    limit: Annotated[int, Query(ge=1, le=100)] = 20, offset: Annotated[int, Query(ge=0)] = 0,
):
    query = _users_query()
    if q := q.strip().lstrip("@"):
        match = [User.username.icontains(q, autoescape=True), User.first_name.icontains(q, autoescape=True)]
        if q.isdigit() and len(q) < 19:
            match.append(User.id == int(q))
        query = query.where(or_(*match))
    rows = await session.execute(query.order_by(User.last_seen_at.desc(), User.id).limit(limit).offset(offset))
    return [_user_out(*row) for row in rows]


@router.patch("/users/{user_id}", response_model=AdminUserOut)
async def update_user(user_id: int, body: UserPatch, admin: AdminUser, session: DbSession) -> AdminUserOut:
    user = await session.get(User, user_id)
    if user is None:
        raise AppError("not_found")
    changes = body.model_dump(exclude_unset=True)
    if changes.get("is_blocked") and user_id in get_settings().admins:
        raise AppError("bad_request", "Adminni bloklab bo‘lmaydi.")
    if changes.get("is_blocked") is not None:
        user.is_blocked = changes["is_blocked"]
    if "daily_limit" in changes:
        user.daily_limit = changes["daily_limit"]  # null = umumiy limit
    await session.commit()
    return _user_out(*(await session.execute(_users_query().where(User.id == user_id))).one())
