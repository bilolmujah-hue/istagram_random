import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.errors import error_payload
from app.models import ACTIVE, Analysis, Comment, Draw
from app.services.avatars import proxied
from app.services.pool import how
from app.services.selection import Entry, Filters


class SubmitIn(BaseModel):
    url: str = Field(max_length=2000)


class DrawIn(BaseModel):
    mode: Literal["random", "top_likes", "zero_likes"]
    filters: Filters = Field(default_factory=Filters)
    again: bool = False


class CountOut(BaseModel):
    people: int
    comments: int


class CommentOut(BaseModel):
    comment_id: str
    username: str
    text: str
    likes: int
    posted_at: datetime | None
    avatar: str | None
    is_verified: bool

    @classmethod
    def of(cls, c: Comment | Entry) -> "CommentOut":
        return cls(
            comment_id=c.comment_id, username=c.username, text=c.text, likes=c.likes, posted_at=c.posted_at,
            avatar=proxied(c.avatar_url), is_verified=c.is_verified,
        )

    @classmethod
    def of_snapshot(cls, s: dict[str, Any]) -> "CommentOut":
        return cls(**{k: v for k, v in s.items() if k not in ("avatar_url", "owner_id")}, avatar=proxied(s.get("avatar_url")))


class CommentsOut(BaseModel):
    items: list[CommentOut]
    total: int


class TopOut(BaseModel):
    items: list[CommentOut]
    is_tie: bool


class ErrorOut(BaseModel):
    code: str
    title: str
    message: str
    action: str


class FaceOut(BaseModel):
    """Shardagi odam."""

    username: str
    avatar: str | None

    @classmethod
    def of(cls, p: dict[str, Any]) -> "FaceOut":
        return cls(username=p["username"], avatar=proxied(p.get("avatar_url")))


class AnalysisOut(BaseModel):
    id: uuid.UUID
    url: str
    shortcode: str
    status: str
    created_at: datetime
    elapsed_seconds: int
    collected: int
    loaded_count: int
    unique_authors: int
    zero_like_count: int
    likes_count: int | None
    comments_count: int | None
    target_users: int
    days: int
    how: str
    stop_reason: str | None
    faces: list[FaceOut] = Field(default_factory=list)
    is_expired: bool
    owner_username: str | None
    finished_at: datetime | None
    error: ErrorOut | None

    @classmethod
    def of(cls, a: Analysis, faces: bool = False) -> "AnalysisOut":
        run = a.run
        end = run.finished_at or datetime.now(UTC)
        return cls(
            id=a.id, url=run.url, shortcode=run.shortcode, status=run.status, created_at=a.created_at,
            elapsed_seconds=max(0, int((end - run.created_at).total_seconds())),
            collected=run.collected, loaded_count=run.loaded_count, unique_authors=run.unique_authors,
            zero_like_count=run.zero_like_count, likes_count=run.likes_count, comments_count=run.comments_count,
            target_users=run.target_users, days=run.days, how=how(run.method, run.days), stop_reason=run.stop_reason,
            faces=[FaceOut.of(p) for p in run.preview] if faces else [],
            is_expired=run.comments_deleted_at is not None,
            owner_username=run.owner_username, finished_at=run.finished_at,
            error=ErrorOut(**error_payload(run.error_code or "internal")) if run.status == "failed" else None,
        )

    @property
    def active(self) -> bool:
        return self.status in ACTIVE


class DrawOut(BaseModel):
    id: str
    analysis_id: uuid.UUID | None
    mode: str
    attempt: int
    total_attempts: int
    excluded_previous: bool
    filters: dict[str, Any]
    participants: int
    eligible_comments: int
    loaded_count: int
    comments_count: int | None
    winners: list[CommentOut]
    reserves: list[CommentOut]
    people: int  # tanlovga olingan hamma odam
    how: str
    is_tie: bool
    post_url: str
    created_at: datetime
    public_url: str
    reel: list[FaceOut] = Field(default_factory=list)  # faqat animatsiya uchun

    @classmethod
    def of(cls, d: Draw, total: int, webapp_url: str, public: bool = False) -> "DrawOut":
        return cls(
            id=d.id, analysis_id=None if public else d.analysis_id, mode=d.mode, attempt=d.attempt,
            total_attempts=total, excluded_previous=d.excluded_previous, filters=d.filters,
            participants=d.participants, eligible_comments=d.eligible_comments, loaded_count=d.loaded_count,
            comments_count=d.comments_count, winners=[CommentOut.of_snapshot(w) for w in d.winners],
            reserves=[CommentOut.of_snapshot(w) for w in d.reserves], people=d.people or d.participants, how=how(d.method, d.days),
            is_tie=d.is_tie, post_url=d.post_url,
            created_at=d.created_at, public_url=f"{webapp_url}/r/{d.id}",
        )


class DrawBrief(BaseModel):
    id: str
    mode: str
    attempt: int
    post_url: str
    winners: list[str]
    avatar: str | None
    participants: int
    created_at: datetime


class MeOut(BaseModel):
    id: int
    first_name: str
    is_admin: bool
    used_today: int
    daily_limit: int
    target_users: int


class LimitsIn(BaseModel):
    target_users: int
    max_paid_comments: int
    daily_limit_per_user: int
    daily_limit_global: int


class UserPatch(BaseModel):
    is_blocked: bool | None = None
    daily_limit: int | None = Field(None, ge=0, le=1000)


class AdminUserOut(BaseModel):
    id: int
    username: str | None
    first_name: str
    is_blocked: bool
    daily_limit: int | None
    runs_total: int
    runs_today: int
    last_seen_at: datetime


class AdminErrorOut(BaseModel):
    code: str
    title: str
    detail: str
    url: str
    created_at: datetime


class AdminOut(BaseModel):
    users_total: int
    users_today: int
    runs_today: int
    failed_today: int
    comments_today: int
    draws_today: int
    cost_today: float
    cost_month: float
    limits: LimitsIn
    errors: list[AdminErrorOut]


class BotOut(BaseModel):
    username: str | None


class OkOut(BaseModel):
    ok: bool = True
