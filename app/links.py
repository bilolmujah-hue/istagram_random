import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.errors import AppError

_URL = re.compile(r"(?:https?://)?(?:[\w-]+\.)*instagram\.com/[^\s<>\"']*", re.IGNORECASE)
_CODE = re.compile(r"[A-Za-z0-9_-]{5,64}")
_USER = re.compile(r"[A-Za-z0-9._]{1,30}")
_KINDS = {"p": "p", "reel": "reel", "reels": "reel", "tv": "tv"}
_HOSTS = {"instagram.com", "www.instagram.com", "m.instagram.com"}
_NOT_PROFILES = {"explore", "accounts", "direct", "about", "developer", "legal", "web", "audio"}


@dataclass(frozen=True)
class PostLink:
    shortcode: str
    url: str
    owner: str | None = None


def parse_link(text: str) -> PostLink:
    """Matndan Instagram post havolasini topadi va tozalangan ko'rinishini qaytaradi."""
    text = text.strip()
    match = _URL.search(text[:2000])
    # "evil.com/instagram.com/p/..." yoki "notinstagram.com" havola hisoblanmaydi
    if not match or (match.start() > 0 and re.match(r"[\w./@:-]", text[match.start() - 1])):
        raise AppError("bad_link")
    raw = match.group(0)
    parts = urlsplit(raw if "://" in raw else f"https://{raw}")
    if (parts.hostname or "").lower() not in _HOSTS:
        raise AppError("bad_link")

    path = [p for p in parts.path.split("/") if p]
    if not path:
        raise AppError("bad_link")
    head = path[0].lower()
    if head in ("stories", "s"):
        raise AppError("story_link")
    if head == "share":
        raise AppError("share_link")

    owner = None
    if head not in _KINDS and len(path) >= 3 and path[1].lower() in _KINDS and _USER.fullmatch(path[0]):
        owner, path = path[0].lower(), path[1:]
        head = path[0].lower()
    if head in _KINDS:
        if len(path) < 2 or not _CODE.fullmatch(path[1]) or (head == "reels" and path[1] == "audio"):
            raise AppError("bad_link")
        return PostLink(path[1], f"https://www.instagram.com/{_KINDS[head]}/{path[1]}/", owner)
    if head not in _NOT_PROFILES and _USER.fullmatch(path[0]):
        raise AppError("profile_link")
    raise AppError("bad_link")
