import secrets
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

ACTIVE = ("queued", "collecting", "sorting")


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True), dict[str, Any]: JSONB, list[Any]: JSONB}


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    username: Mapped[str | None] = mapped_column(String(64))
    first_name: Mapped[str] = mapped_column(String(128), default="")
    is_blocked: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), default=False)
    daily_limit: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[int] = mapped_column(Integer)


class Run(Base):
    """Bitta postning bitta (pullik) yig'ish ishi. Bir necha foydalanuvchi bo'lishishi mumkin."""

    __tablename__ = "runs"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shortcode: Mapped[str] = mapped_column(String(64))
    url: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(16), default="queued")
    error_code: Mapped[str | None] = mapped_column(String(32))
    error_detail: Mapped[str | None] = mapped_column(Text)
    requested_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    max_comments: Mapped[int] = mapped_column(Integer)
    external_run_id: Mapped[str | None] = mapped_column(String(64))
    dataset_id: Mapped[str | None] = mapped_column(String(64))
    start_attempted_at: Mapped[datetime | None]
    collected: Mapped[int] = mapped_column(Integer, default=0)
    loaded_count: Mapped[int] = mapped_column(Integer, default=0)
    unique_authors: Mapped[int] = mapped_column(Integer, default=0)
    zero_like_count: Mapped[int] = mapped_column(Integer, default=0)
    likes_count: Mapped[int | None] = mapped_column(BigInteger)
    comments_count: Mapped[int | None] = mapped_column(BigInteger)
    owner_username: Mapped[str | None] = mapped_column(String(64))
    is_partial: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), default=False)
    target_users: Mapped[int] = mapped_column(Integer, server_default=text("0"), default=0)
    paid_count: Mapped[int] = mapped_column(Integer, server_default=text("0"), default=0)
    # Qanday olingani (app/services/pool.py), necha xil kundan va nega to'xtagani
    method: Mapped[str | None] = mapped_column(String(16))
    days: Mapped[int] = mapped_column(Integer, server_default=text("0"), default=0)
    stop_reason: Mapped[str | None] = mapped_column(String(16))
    # Ochilgan har bir pullik so'rov: qayta ishga tushganda davom ettirish va pul hisobi uchun
    parts: Mapped[list[Any]] = mapped_column(server_default=text("'[]'"), default=list)
    # Sharlarga chiziladigan odamlar: [{"username", "avatar_url"}]
    preview: Mapped[list[Any]] = mapped_column(server_default=text("'[]'"), default=list)
    # Run'ni bir vaqtda faqat bitta jarayon yuritadi
    worker: Mapped[str | None] = mapped_column(String(32))
    heartbeat_at: Mapped[datetime | None]
    # Eski (100 talik) tanlovlar uchun: eng yangi kommentlar edi
    is_newest: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), default=False)
    cost_usd: Mapped[float] = mapped_column(Float, default=0)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]
    comments_deleted_at: Mapped[datetime | None]

    __table_args__ = (
        # Bir post uchun bir vaqtda faqat bitta run: baza darajasidagi kafolat
        Index(
            "uq_runs_active_shortcode",
            "shortcode",
            unique=True,
            postgresql_where=text("status IN ('queued','collecting','sorting')"),
        ),
        Index("ix_runs_shortcode_finished", "shortcode", "finished_at"),
        Index("ix_runs_user_created", "requested_by", "created_at"),
        Index("ix_runs_created", "created_at"),
    )


class Analysis(Base):
    """Foydalanuvchining shaxsiy tahlili; kommentlar umumiy Run'da turadi."""

    __tablename__ = "analyses"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.id"))
    source: Mapped[str] = mapped_column(String(8), default="app")  # app | bot
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    viewed_at: Mapped[datetime | None]
    notified_at: Mapped[datetime | None]
    run: Mapped[Run] = relationship(lazy="joined")

    __table_args__ = (
        UniqueConstraint("user_id", "run_id"),
        Index("ix_analyses_user_created", "user_id", "created_at"),
        Index("ix_analyses_run", "run_id"),
    )


class Comment(Base):
    __tablename__ = "comments"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    comment_id: Mapped[str] = mapped_column(String(64))
    username: Mapped[str] = mapped_column(String(64))
    owner_id: Mapped[str | None] = mapped_column(String(32))
    avatar_url: Mapped[str | None] = mapped_column(Text)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    text: Mapped[str] = mapped_column(Text, default="")
    likes: Mapped[int] = mapped_column(Integer, default=0)
    posted_at: Mapped[datetime | None]

    __table_args__ = (
        UniqueConstraint("run_id", "comment_id"),
        Index("ix_comments_run_likes", "run_id", "likes"),
        Index("ix_comments_run_posted", "run_id", "posted_at"),
    )


class Draw(Base):
    """O'zgarmas tanlov yozuvi. Tahrirlash yoki o'chirish endpointi yo'q."""

    __tablename__ = "draws"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: secrets.token_urlsafe(16))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    analysis_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("analyses.id"))
    shortcode: Mapped[str] = mapped_column(String(64))
    post_url: Mapped[str] = mapped_column(String(255))
    mode: Mapped[str] = mapped_column(String(16))  # random | top_likes | zero_likes
    attempt: Mapped[int] = mapped_column(Integer)
    excluded_previous: Mapped[bool] = mapped_column(Boolean, default=False)
    filters: Mapped[dict[str, Any]]
    participants: Mapped[int] = mapped_column(Integer)
    eligible_comments: Mapped[int] = mapped_column(Integer)
    loaded_count: Mapped[int] = mapped_column(Integer)
    comments_count: Mapped[int | None] = mapped_column(BigInteger)
    winners: Mapped[list[Any]]
    reserves: Mapped[list[Any]]
    people: Mapped[int | None] = mapped_column(Integer)  # tanlovga olingan hamma odam
    method: Mapped[str | None] = mapped_column(String(16))
    days: Mapped[int] = mapped_column(Integer, server_default=text("0"), default=0)
    is_newest: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), default=False)
    is_tie: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    __table_args__ = (
        UniqueConstraint("user_id", "shortcode", "mode", "attempt"),
        Index("ix_draws_user_created", "user_id", "created_at"),
        Index("ix_draws_analysis", "analysis_id"),
    )


class SavedAvatar(Base):
    """G'olib avatarlari: Instagram havolasi bir necha soatda eskiradi."""

    __tablename__ = "saved_avatars"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    content_type: Mapped[str] = mapped_column(String(32))
    data: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
