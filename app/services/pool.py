"""Tanlov kimlar ichida o'tgani va ular qanday olingani: hamma joyda bir xil va rost matn."""


def number(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def short(value: int) -> str:
    """47211 -> 47.2K, 1096982 -> 1.1M; 10 000 gacha to'liq son."""
    if value < 10_000:
        return number(value)
    scaled, unit = (value / 1_000_000, "M") if value >= 999_950 else (value / 1000, "K")
    return f"{scaled:.1f}".removesuffix(".0") + unit


def how(method: str | None, days: int) -> str:
    if method == "days":
        return f"postning {days} xil kunidan olindi"
    if method == "all":
        return "postdagi ochiq kommentlardan olindi"
    if method == "mixed":
        return "eng yangi va eskiroq kommentlardan olindi"
    return "eng yangi kommentlardan olindi"


def picked_from(mode: str, participants: int) -> str:
    if mode == "top_likes":
        return f"Tanlovdagi {number(participants)} kishi ichida"
    return f"{number(participants)} kishi ichidan tanlandi"


def numbers(comments: int | None, people: int, participants: int) -> str:
    """Postda 47.5K komment, tanlovda 1 000 kishi"""
    text = f"tanlovda {number(people)} kishi"
    if comments is not None:
        text = f"Postda {short(comments)} komment, {text}"
    if participants != people:
        text += f", qatnashdi {number(participants)}"
    return text[0].upper() + text[1:]
