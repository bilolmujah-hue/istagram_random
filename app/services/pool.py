"""Tanlov qaysi kommentlar ichida o'tganini hamma joyda bir xil va rost yozish uchun."""

from collections.abc import Sequence
from datetime import datetime


def number(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def short(value: int) -> str:
    """47211 -> 47.2K, 1096982 -> 1.1M; 10 000 gacha to'liq son."""
    if value < 10_000:
        return number(value)
    scaled, unit = (value / 1_000_000, "M") if value >= 999_950 else (value / 1000, "K")
    return f"{scaled:.1f}".removesuffix(".0") + unit


def is_newest_first(times: Sequence[datetime | None]) -> bool:
    known = [t for t in times if t is not None]
    return bool(known) and len(known) == len(times) and all(a >= b for a, b in zip(known, known[1:], strict=False))


def pool_text(count: int, newest: bool) -> str:
    return f"{'eng yangi ' if newest else ''}{number(count)} ta komment"


def picked_from(mode: str, count: int, newest: bool) -> str:
    text = pool_text(count, newest)
    if mode == "top_likes":
        return f"Yuklangan {text} ichida"
    return f"{text[0].upper()}{text[1:]} ichidan tanlandi"
