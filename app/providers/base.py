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
    owner_id: str | None = None
    avatar_url: str | None = None
    is_verified: bool = False
    post_owner: str | None = None
    post_likes: int | None = None
    post_comments: int | None = None


@dataclass(frozen=True)
class Query:
    """Bitta pullik so'rov. limit - ko'pi bilan nechta kommentga pul to'lanadi."""

    url: str
    limit: int
    newer: datetime | None = None
    older: datetime | None = None
    exclude: tuple[str, ...] = ()


@dataclass(frozen=True)
class RemoteRun:
    run_id: str
    dataset_id: str | None
    state: Literal["running", "succeeded", "failed", "timed_out"]
    message: str = ""


class ProviderError(Exception):
    """code - app.errors dagi kalit, yoki "busy": parallel run'lar chegarasi to'lgan.

    ambiguous: so'rov yetib borgan-bormagani noma'lum, ya'ni pul ketgan bo'lishi mumkin.
    """

    def __init__(self, code: str, detail: str = "", ambiguous: bool = False) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.ambiguous = ambiguous


class CommentProvider(Protocol):
    poll_interval: float
    cost_per_1000: float

    def born(self, url: str) -> datetime | None:
        """Post qachon chiqqani (bepul, tarmoqsiz)."""
        ...

    async def start(self, query: Query, timeout: int) -> RemoteRun: ...  # noqa: ASYNC109

    async def get(self, run_id: str) -> RemoteRun: ...

    async def items(self, dataset_id: str, offset: int) -> tuple[list[CommentItem], int]:
        """offset'dan keyingi kommentlar va o'qilgan qatorlar soni (yaroqsizlari ham sanaladi)."""
        ...

    async def abort(self, run_id: str) -> None: ...

    async def failure_reason(self, run: RemoteRun) -> str:
        """Muvaffaqiyatsiz yoki bo'sh run sababini xato kodiga aylantiradi."""
        ...

    async def close(self) -> None: ...
