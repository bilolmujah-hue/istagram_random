"""Tanlovning sof mantig'i: bazasiz, to'liq testlanadi."""

import re
import secrets
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.errors import AppError

_rng = secrets.SystemRandom()
_MENTION = re.compile(r"(?<![\w.@])@([A-Za-z0-9_](?:[A-Za-z0-9_.]{0,28}[A-Za-z0-9_])?)")
_APOSTROPHES = str.maketrans({c: "'" for c in "‘’ʻʼ`´′"})
_LATE = datetime.max.replace(tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class Entry:
    comment_id: str
    username: str
    text: str
    likes: int
    posted_at: datetime | None
    avatar_url: str | None = None
    is_verified: bool = False


def clean_username(value: str) -> str:
    value = value.strip().split("?")[0].rstrip("/")
    return value.rsplit("/", 1)[-1].lstrip("@").lower()


def normalize(value: str) -> str:
    return value.translate(_APOSTROPHES).casefold()


class Filters(BaseModel):
    winners: int = Field(1, ge=1, le=10)
    reserves: int = Field(0, ge=0, le=5)
    unique_people: bool = True
    exclude_owner: bool = False
    owner_username: str = Field("", max_length=100)
    keywords: list[str] = Field(default_factory=list, max_length=20)
    min_mentions: int = Field(0, ge=0, le=20)
    min_likes: int = Field(0, ge=0, le=10_000_000)
    max_likes: int | None = Field(None, ge=0)
    exclude_usernames: list[str] = Field(default_factory=list, max_length=200)

    @field_validator("owner_username")
    @classmethod
    def _owner(cls, value: str) -> str:
        return clean_username(value)

    @field_validator("exclude_usernames")
    @classmethod
    def _users(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(u[:64] for u in map(clean_username, value) if u))

    @field_validator("keywords")
    @classmethod
    def _keywords(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(k.strip()[:100] for k in value if k.strip()))


@dataclass(frozen=True)
class Outcome:
    winners: list[Entry]
    reserves: list[Entry]
    participants: int
    eligible_comments: int


def mentions(entry: Entry) -> set[str]:
    """Alohida odamlar soni: bitta do'stni 5 marta yozish 1 ta, o'zini belgilash 0 ta."""
    return {m.lower() for m in _MENTION.findall(entry.text)} - {entry.username}


def apply_filters(entries: Iterable[Entry], filters: Filters) -> list[Entry]:
    excluded = set(filters.exclude_usernames)
    if filters.exclude_owner:
        if not filters.owner_username:
            raise AppError("bad_request", "Post egasining username’ini yozing.")
        excluded.add(filters.owner_username)
    words = [normalize(k) for k in filters.keywords]
    result = []
    for entry in entries:
        if entry.username in excluded or entry.likes < filters.min_likes:
            continue
        if filters.max_likes is not None and entry.likes > filters.max_likes:
            continue
        if words:
            text = normalize(entry.text)
            if not any(w in text for w in words):
                continue
        if filters.min_mentions and len(mentions(entry)) < filters.min_mentions:
            continue
        result.append(entry)
    return result


def count_people(entries: Iterable[Entry]) -> int:
    return len({e.username for e in entries})


def pick(entries: Iterable[Entry], filters: Filters, previous: Collection[str] = ()) -> Outcome:
    """Tasodifiy tanlov.

    unique_people yoqilgan: har odam teng imkoniyatga ega.
    O'chirilgan: har komment bitta imkoniyat, lekin bitta odam bir tanlovda ikki marta yutmaydi.
    """
    eligible = apply_filters(entries, filters)
    if not eligible:
        raise AppError("no_participants")
    pool = [e for e in eligible if e.username not in previous] if previous else eligible
    if not pool:
        raise AppError("all_drawn")
    by_user: dict[str, list[Entry]] = {}
    for entry in pool:
        by_user.setdefault(entry.username, []).append(entry)
    need = filters.winners + filters.reserves
    if need > len(by_user):
        left = "Qolgan mos" if previous else "Mos"
        raise AppError(
            "too_many_winners",
            f"{left} ishtirokchilar {len(by_user)} ta, siz esa {need} ta (g‘olib va zaxira) so‘radingiz. "
            "Sonini kamaytiring yoki shartlarni yumshating.",
        )
    if filters.unique_people:
        chosen = [_rng.choice(by_user[u]) for u in _rng.sample(list(by_user), need)]
    else:
        chosen, seen = [], set()
        for entry in _rng.sample(pool, len(pool)):
            if entry.username not in seen:
                seen.add(entry.username)
                chosen.append(entry)
                if len(chosen) == need:
                    break
    return Outcome(chosen[: filters.winners], chosen[filters.winners :], len(by_user), len(pool))


def top_liked(entries: Iterable[Entry], size: int = 10) -> tuple[list[Entry], bool]:
    ranked = sorted(entries, key=lambda e: (-e.likes, e.posted_at or _LATE, e.comment_id))[:size]
    return ranked, len(ranked) > 1 and ranked[0].likes == ranked[1].likes


def snapshot(entry: Entry) -> dict[str, Any]:
    return {
        "comment_id": entry.comment_id,
        "username": entry.username,
        "text": entry.text,
        "likes": entry.likes,
        "posted_at": entry.posted_at.isoformat() if entry.posted_at else None,
        "avatar_url": entry.avatar_url,
        "is_verified": entry.is_verified,
    }
