from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol


@dataclass(frozen=True)
class CommentItem:
    comment_id: str
    username: str
    text: str
    likes: int
    posted_at: datetime | None
    avatar_url: str | None = None
    is_verified: bool = False
    post_likes: int | None = None
    post_comments: int | None = None


@dataclass(frozen=True)
class RemoteRun:
    run_id: str
    dataset_id: str | None
    state: Literal["running", "succeeded", "failed", "timed_out"]
    message: str = ""


class ProviderError(Exception):
    """code - app.errors dagi kalit. ambiguous: so'rov yetib borgan-bormagani noma'lum."""

    def __init__(self, code: str, detail: str = "", ambiguous: bool = False) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.ambiguous = ambiguous


class CommentProvider(Protocol):
    poll_interval: float

    async def start(self, url: str, limit: int) -> RemoteRun: ...

    async def find_started(self, url: str, since: datetime) -> RemoteRun | None:
        """Javobi yo'qolgan start so'rovi aslida run ochgan bo'lsa, o'shani topadi."""
        ...

    async def get(self, run_id: str) -> RemoteRun: ...

    async def count(self, dataset_id: str) -> int: ...

    def items(self, dataset_id: str, limit: int) -> AsyncIterator[CommentItem]: ...

    async def abort(self, run_id: str) -> None: ...

    async def failure_reason(self, run: RemoteRun) -> str:
        """Muvaffaqiyatsiz yoki bo'sh run sababini xato kodiga aylantiradi."""
        ...

    async def close(self) -> None: ...
