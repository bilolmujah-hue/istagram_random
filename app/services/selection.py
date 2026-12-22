"""Tanlovning sof mantig'i: bazasiz, to'liq testlanadi."""

import re
import secrets
from collections.abc import Callable, Collection, Iterable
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
    owner_id: str | None = None

    @property
    def person(self) -> str:
        return self.owner_id or self.username


def clean_username(value: str) -> str:
    value = value.strip().split("?")[0].rstrip("/")
    return value.rsplit("/", 1)[-1].lstrip("@").lower()


def normalize(value: str) -> str:
    return value.translate(_APOSTROPHES).casefold()


class Filters(BaseModel):
    winners: int = Field(1, ge=1, le=10)
    reserves: int = Field(0, ge=0, le=5)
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
    return len({e.person for e in entries})


def pick(entries: Iterable[Entry], filters: Filters, previous: Collection[str] = ()) -> Outcome:
    """Tasodifiy tanlov: har odam bitta imkoniyat, nechta komment yozganidan qat'i nazar.

    previous - oldin chiqqanlarning username yoki ID'lari.
    """
    eligible = apply_filters(entries, filters)
    if not eligible:
        raise AppError("no_participants")
    pool = [e for e in eligible if e.username not in previous and e.person not in previous]
    if not pool:
        raise AppError("all_drawn")
    people: dict[str, list[Entry]] = {}
    for entry in pool:
        people.setdefault(entry.person, []).append(entry)
    need = filters.winners + filters.reserves
    if need > len(people):
        left = "Qolgan mos" if previous else "Mos"
        raise AppError(
            "too_many_winners",
            f"{left} ishtirokchilar {len(people)} ta, siz esa {need} ta (g‘olib va zaxira) so‘radingiz. "
            "Sonini kamaytiring yoki shartlarni yumshating.",
        )
    chosen = [_rng.choice(people[p]) for p in _rng.sample(list(people), need)]
    return Outcome(chosen[: filters.winners], chosen[filters.winners :], len(people), len(pool))


ORDER: dict[str, Callable[[Entry], Any]] = {
    "likes": lambda e: (-e.likes, e.posted_at or _LATE, e.comment_id),
    "new": lambda e: (-e.posted_at.timestamp() if e.posted_at else 0, e.comment_id),
    "old": lambda e: (e.posted_at or _LATE, e.comment_id),
}


def one_per_person(entries: Iterable[Entry], order: str) -> list[Entry]:
    """Tartiblangan ro'yxat; har odamning faqat birinchi (shu tartibdagi eng yaxshi) kommenti qoladi."""
    first: dict[str, Entry] = {}
    for entry in sorted(entries, key=ORDER[order]):
        first.setdefault(entry.person, entry)
    return list(first.values())


def top_liked(entries: Iterable[Entry], size: int = 10) -> tuple[list[Entry], bool]:
    ranked = one_per_person(entries, "likes")[:size]
    return ranked, len(ranked) > 1 and ranked[0].likes == ranked[1].likes


def snapshot(entry: Entry) -> dict[str, Any]:
    return {
        "comment_id": entry.comment_id,
        "username": entry.username,
        "owner_id": entry.owner_id,
        "text": entry.text,
        "likes": entry.likes,
        "posted_at": entry.posted_at.isoformat() if entry.posted_at else None,
        "avatar_url": entry.avatar_url,
        "is_verified": entry.is_verified,
    }
