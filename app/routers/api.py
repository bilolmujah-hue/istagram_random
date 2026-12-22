import random
import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Query, Request, Response
from sqlalchemy import select

from app.auth import CurrentUser, DbSession
from app.config import get_settings
from app.errors import AppError
from app.links import parse_link
from app.models import ACTIVE, Analysis, Draw
from app.schemas import (
    AnalysisOut,
    BotOut,
    CommentOut,
    CommentsOut,
    CountOut,
    DrawBrief,
    DrawIn,
    DrawOut,
    FaceOut,
    MeOut,
    OkOut,
    SubmitIn,
    TopOut,
)
from app.services.analyses import get_owned, get_ready, submit
from app.services.avatars import proxied, signature_ok
from app.services.draws import create_draw, load_entries, mode_filters, total_attempts
from app.services.jobs import PREVIEW
from app.services.limits import get_limits, used_today
from app.services.ratelimit import throttle
from app.services.selection import apply_filters, count_people, one_per_person, top_liked

router = APIRouter(prefix="/api")
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]


@router.get("/me", response_model=MeOut)
async def me(user: CurrentUser, session: DbSession) -> MeOut:
    limits = await get_limits(session)
    return MeOut(
        id=user.id, first_name=user.first_name, is_admin=user.id in get_settings().admins,
        used_today=(await used_today(session, user.id))[0],
        daily_limit=user.daily_limit if user.daily_limit is not None else limits["daily_limit_per_user"],
        target_users=limits["target_users"],
    )


@router.post("/analyses", response_model=AnalysisOut)
async def create_analysis(body: SubmitIn, user: CurrentUser, session: DbSession, request: Request) -> AnalysisOut:
    throttle("submit", user.id, 20)
    analysis, created = await submit(session, user, parse_link(body.url))
    if created:
        request.app.state.jobs.spawn(analysis.run_id)
    return AnalysisOut.of(analysis)


@router.get("/analyses", response_model=list[AnalysisOut])
async def list_analyses(user: CurrentUser, session: DbSession, limit: Limit = 20, offset: Offset = 0):
    rows = await session.scalars(
        select(Analysis).where(Analysis.user_id == user.id)
        .order_by(Analysis.created_at.desc()).limit(limit).offset(offset)
    )
    return [AnalysisOut.of(a) for a in rows]


@router.get("/analyses/{analysis_id}", response_model=AnalysisOut)
async def read_analysis(analysis_id: uuid.UUID, user: CurrentUser, session: DbSession) -> AnalysisOut:
    analysis = await get_owned(session, user, analysis_id)
    if analysis.viewed_at is None and analysis.run.status not in ACTIVE:
        analysis.viewed_at = datetime.now(UTC)
        await session.commit()
    return AnalysisOut.of(analysis, faces=True)


@router.post("/analyses/{analysis_id}/refresh", response_model=AnalysisOut)
async def refresh_analysis(
    analysis_id: uuid.UUID, user: CurrentUser, session: DbSession, request: Request
) -> AnalysisOut:
    throttle("submit", user.id, 20)
    old = await get_owned(session, user, analysis_id)
    analysis, created = await submit(session, user, parse_link(old.run.url), refresh=True)
    if created:
        if old.run.owner_username:
            analysis.run.owner_username = old.run.owner_username
            await session.commit()
        request.app.state.jobs.spawn(analysis.run_id)
    return AnalysisOut.of(analysis)


@router.get("/analyses/{analysis_id}/comments", response_model=CommentsOut)
async def list_comments(
    analysis_id: uuid.UUID, user: CurrentUser, session: DbSession,
    q: Annotated[str, Query(max_length=100)] = "",
    sort: Literal["likes", "new", "old"] = "likes",
    zero: bool = False, limit: Limit = 30, offset: Offset = 0,
) -> CommentsOut:
    analysis = await get_ready(session, user, analysis_id)
    entries = await load_entries(session, analysis.run_id)
    if zero:
        entries = [e for e in entries if e.likes == 0]
    if q := q.strip().casefold():
        entries = [e for e in entries if q in e.text.casefold() or q.lstrip("@") in e.username]
    people = one_per_person(entries, sort)  # har odam bir marta
    return CommentsOut(items=[CommentOut.of(e) for e in people[offset : offset + limit]], total=len(people))


@router.get("/analyses/{analysis_id}/top", response_model=TopOut)
async def top_comments(analysis_id: uuid.UUID, user: CurrentUser, session: DbSession) -> TopOut:
    analysis = await get_ready(session, user, analysis_id)
    ranked, tie = top_liked(await load_entries(session, analysis.run_id))
    return TopOut(items=[CommentOut.of(e) for e in ranked], is_tie=tie and ranked[0].likes > 0)


@router.post("/analyses/{analysis_id}/count", response_model=CountOut)
async def count_participants(
    analysis_id: uuid.UUID, body: DrawIn, user: CurrentUser, session: DbSession
) -> CountOut:
    analysis = await get_ready(session, user, analysis_id)
    entries = apply_filters(await load_entries(session, analysis.run_id), mode_filters(body.mode, body.filters))
    return CountOut(people=count_people(entries), comments=len(entries))


@router.post("/analyses/{analysis_id}/draws", response_model=DrawOut)
async def make_draw(
    analysis_id: uuid.UUID, body: DrawIn, user: CurrentUser, session: DbSession,
    request: Request, background: BackgroundTasks,
) -> DrawOut:
    throttle("draw", user.id, 30)
    analysis = await get_ready(session, user, analysis_id)
    draw = await create_draw(session, user, analysis, body.mode, body.filters, body.again)
    background.add_task(request.app.state.avatars.save, [*draw.winners, *draw.reserves])
    out = DrawOut.of(draw, await total_attempts(session, draw), get_settings().webapp_url)
    if body.mode != "top_likes":
        pool = apply_filters(await load_entries(session, analysis.run_id), mode_filters(body.mode, body.filters))
        people = list({e.person: e for e in pool}.values())
        out.reel = [
            FaceOut(username=e.username, avatar=proxied(e.avatar_url))
            for e in random.sample(people, min(PREVIEW, len(people)))
        ]
    return out


@router.get("/draws", response_model=list[DrawBrief])
async def list_draws(user: CurrentUser, session: DbSession, limit: Limit = 20, offset: Offset = 0):
    rows = await session.scalars(
        select(Draw).where(Draw.user_id == user.id).order_by(Draw.created_at.desc()).limit(limit).offset(offset)
    )
    return [
        DrawBrief(
            id=d.id, mode=d.mode, attempt=d.attempt, post_url=d.post_url,
            winners=[w["username"] for w in d.winners], avatar=proxied(d.winners[0].get("avatar_url")),
            participants=d.participants, created_at=d.created_at,
        )
        for d in rows
    ]


async def _own_draw(session: DbSession, user_id: int, draw_id: str) -> Draw:
    draw = await session.get(Draw, draw_id)
    if draw is None or draw.user_id != user_id:
        raise AppError("not_found")
    return draw


@router.get("/draws/{draw_id}", response_model=DrawOut)
async def read_draw(draw_id: str, user: CurrentUser, session: DbSession) -> DrawOut:
    draw = await _own_draw(session, user.id, draw_id)
    return DrawOut.of(draw, await total_attempts(session, draw), get_settings().webapp_url)


@router.post("/draws/{draw_id}/share", response_model=OkOut)
async def share_draw(draw_id: str, user: CurrentUser, session: DbSession, request: Request) -> OkOut:
    draw = await _own_draw(session, user.id, draw_id)
    throttle("share", user.id, 6)
    await request.app.state.telegram.send_card(user.id, draw)
    return OkOut()


@router.get("/public/bot", response_model=BotOut)
async def public_bot(request: Request) -> BotOut:
    return BotOut(username=request.app.state.telegram.username)


@router.get("/public/draws/{draw_id}", response_model=DrawOut)
async def public_draw(draw_id: str, session: DbSession) -> DrawOut:
    draw = await session.get(Draw, draw_id)
    if draw is None:
        raise AppError("not_found", "Bunday natija yo‘q. Havola to‘liq nusxalanganini tekshiring.")
    return DrawOut.of(draw, await total_attempts(session, draw), get_settings().webapp_url, public=True)


@router.get("/avatar", response_class=Response)
async def avatar(
    request: Request, u: Annotated[str, Query(max_length=2000)], s: Annotated[str, Query(max_length=64)]
) -> Response:
    if not signature_ok(u, s):
        raise AppError("not_found")
    found = await request.app.state.avatars.fetch(u)
    if found is None:
        return Response(status_code=404, headers={"Cache-Control": "public, max-age=600"})
    return Response(found[1], media_type=found[0], headers={"Cache-Control": "public, max-age=86400"})
