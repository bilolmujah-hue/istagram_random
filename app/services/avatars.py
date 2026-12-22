import asyncio
import hashlib
import hmac
import ipaddress
import logging
import socket
from typing import Any
from urllib.parse import quote, urlsplit

import httpx
from sqlalchemy.dialects.postgresql import insert

from app.config import get_settings
from app.db import Session
from app.models import SavedAvatar

log = logging.getLogger(__name__)
MAX_BYTES = 2 * 1024 * 1024
TYPES = {"image/jpeg", "image/png", "image/webp"}
SUFFIXES = (".cdninstagram.com", ".fbcdn.net")


def host_allowed(url: str) -> bool:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    return (
        parts.scheme == "https" and port in (None, 443) and parts.username is None and host.endswith(SUFFIXES)
    )


def _sign(url: str) -> str:
    secret = (get_settings().webhook_secret or "local-dev").encode()
    return hmac.new(secret, b"avatar:" + url.encode(), hashlib.sha256).hexdigest()[:32]


def proxied(url: str | None) -> str | None:
    if not url or not host_allowed(url):
        return None
    return f"/api/avatar?u={quote(url, safe='')}&s={_sign(url)}"


def signature_ok(url: str, signature: str) -> bool:
    return hmac.compare_digest(_sign(url).encode(), signature.encode())


def key_of(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()


class AvatarService:
    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self.client = client or httpx.AsyncClient(timeout=8, follow_redirects=False)

    async def close(self) -> None:
        await self.client.aclose()

    async def _public_host(self, host: str) -> bool:
        try:
            infos = await asyncio.get_running_loop().getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        except OSError:
            return False
        return bool(infos) and all(ipaddress.ip_address(i[4][0]).is_global for i in infos)

    async def fetch(self, url: str) -> tuple[str, bytes] | None:
        async with Session() as session:
            if saved := await session.get(SavedAvatar, key_of(url)):
                return saved.content_type, saved.data
        if not host_allowed(url) or not await self._public_host(urlsplit(url).hostname or ""):
            return None
        try:
            async with self.client.stream("GET", url, follow_redirects=False) as response:
                kind = response.headers.get("content-type", "").split(";")[0].strip().lower()
                if response.status_code != 200 or kind not in TYPES:
                    return None
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        return None
        except httpx.HTTPError as exc:
            log.info("Avatar olinmadi: %s", type(exc).__name__)
            return None
        return kind, bytes(body)

    async def save(self, people: list[dict[str, Any]]) -> None:
        for person in people:
            url = person.get("avatar_url")
            if not url or not (found := await self.fetch(url)):
                continue
            async with Session() as session:
                await session.execute(
                    insert(SavedAvatar).values(key=key_of(url), content_type=found[0], data=found[1])
                    .on_conflict_do_nothing()
                )
                await session.commit()
