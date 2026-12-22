import asyncio
import logging
from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from typing import Any

import httpx

from app.config import APIFY_MAX_COMMENTS
from app.providers.base import CommentItem, ProviderError, RemoteRun

log = logging.getLogger(__name__)
API = "https://api.apify.com/v2"
PAGE = 1000
_STATES = {
    "SUCCEEDED": "succeeded",
    "FAILED": "failed",
    "ABORTED": "failed",
    "ABORTING": "failed",
    "TIMED-OUT": "timed_out",
    "TIMING-OUT": "timed_out",
}


def classify_message(message: str) -> str | None:
    """Actor xabaridan sababni aniqlaydi. Noma'lum bo'lsa None."""
    m = message.lower()
    if any(w in m for w in ("comments are off", "turned off", "comments disabled", "disabled comments",
                            "commenting is off", "commenting has been")):
        return "comments_disabled"
    if any(w in m for w in ("private", "deleted", "not found", "unavailable", "removed", "could not be read",
                            "cannot be read", "can't be read", "could not read", "does not exist")):
        return "post_unavailable"
    if any(w in m for w in ("no comments", "0 comments", "has no comment")):
        return "no_comments"
    return None


def to_int(value: Any) -> int | None:
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def parse_item(row: dict[str, Any]) -> CommentItem | None:
    comment_id, username = row.get("commentId"), row.get("ownerUsername")
    if not comment_id or not username:
        return None
    posted_at = None
    if row.get("timestamp"):
        try:
            posted_at = datetime.fromisoformat(str(row["timestamp"]).replace("Z", "+00:00"))
        except ValueError:
            posted_at = None
    if posted_at and posted_at.tzinfo is None:
        posted_at = None
    return CommentItem(
        comment_id=str(comment_id)[:64],
        username=str(username).lower()[:64],
        text=str(row.get("text") or "").replace("\x00", ""),
        likes=to_int(row.get("likesCount")) or 0,
        posted_at=posted_at,
        avatar_url=str(row["ownerProfilePicUrl"]) if row.get("ownerProfilePicUrl") else None,
        is_verified=row.get("ownerIsVerified") is True,
        post_likes=to_int(row.get("postLikesCount")),
        post_comments=to_int(row.get("postCommentsCount")),
    )


class ApifyProvider:
    poll_interval = 2.5

    def __init__(
        self, token: str, actor: str, timeout: int = 300, cost_per_1000: float = 0.40,
        client: httpx.AsyncClient | None = None, retry_delay: float = 1.0,
    ) -> None:
        self.actor = actor.replace("/", "~")
        self.timeout = timeout
        self.cost_per_1000 = cost_per_1000
        self.token = token
        self.retry_delay = retry_delay
        # Token faqat header'da: URL loglarga tushadi
        self.client = client or httpx.AsyncClient(timeout=httpx.Timeout(30, connect=10))
        self.client.headers["Authorization"] = f"Bearer {token}"

    async def close(self) -> None:
        await self.client.aclose()

    async def _get(self, path: str, **params: Any) -> httpx.Response:
        """Faqat o'qish so'rovlari qayta uriniladi: ular pul yechmaydi."""
        last = ""
        for attempt in range(5):
            if attempt:
                await asyncio.sleep(self.retry_delay * 2 ** (attempt - 1))
            try:
                response = await self.client.get(f"{API}{path}", params=params)
            except httpx.TransportError as exc:
                last = type(exc).__name__
                continue
            if response.status_code == 429 or response.status_code >= 500:
                last = f"HTTP {response.status_code}"
                continue
            self._raise(response)
            return response
        raise ProviderError("network", last)

    @staticmethod
    def _raise(response: httpx.Response) -> None:
        if response.is_success:
            return
        try:
            error = response.json().get("error") or {}
        except ValueError:
            error = {}
        kind = str(error.get("type", ""))
        detail = f"HTTP {response.status_code} {kind}: {str(error.get('message', ''))[:300]}"
        low = detail.lower()
        if response.status_code == 402 or any(
            w in low for w in ("not-enough-usage", "usage-hard-limit", "monthly usage", "insufficient", "exceed your remaining")
        ):
            raise ProviderError("apify_balance", detail)
        if response.status_code in (401, 403, 404):
            raise ProviderError("apify_config", detail)
        raise ProviderError("network" if response.status_code in (408, 429) else "internal", detail)

    async def start(self, url: str, limit: int) -> RemoteRun:
        if not self.token:
            raise ProviderError("apify_config", "APIFY_TOKEN yo'q")
        if not 1 <= limit <= APIFY_MAX_COMMENTS:
            raise ValueError("limit 1..10000 bo'lishi kerak")
        max_charge = round(max(0.05, limit / 1000 * self.cost_per_1000 * 1.25 + 0.01), 2)
        try:
            response = await self.client.post(
                f"{API}/acts/{self.actor}/runs",
                params={"timeout": self.timeout, "maxTotalChargeUsd": max_charge},
                json={"postUrls": url, "maxCommentsPerPost": limit},
            )
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise ProviderError("network", type(exc).__name__) from exc  # so'rov yetib bormagan
        except httpx.TransportError as exc:
            raise ProviderError("network", type(exc).__name__, ambiguous=True) from exc
        if response.status_code >= 500:
            raise ProviderError("network", f"HTTP {response.status_code}", ambiguous=True)
        self._raise(response)
        return self._run(response.json()["data"])

    @staticmethod
    def _run(data: dict[str, Any]) -> RemoteRun:
        return RemoteRun(
            run_id=data["id"],
            dataset_id=data.get("defaultDatasetId"),
            state=_STATES.get(data.get("status", ""), "running"),  # type: ignore[arg-type]
            message=str(data.get("statusMessage") or "")[:500],
        )

    async def find_started(self, url: str, since: datetime) -> RemoteRun | None:
        response = await self._get(f"/acts/{self.actor}/runs", desc=1, limit=20)
        for data in response.json()["data"]["items"]:
            started = datetime.fromisoformat(data["startedAt"].replace("Z", "+00:00"))
            if started < since - timedelta(seconds=10):
                break
            store = data.get("defaultKeyValueStoreId")
            if not store:
                continue
            given = (await self._get(f"/key-value-stores/{store}/records/INPUT")).json()
            if given.get("postUrls") == url:
                return self._run(data)
        return None

    async def get(self, run_id: str) -> RemoteRun:
        return self._run((await self._get(f"/actor-runs/{run_id}")).json()["data"])

    async def count(self, dataset_id: str) -> int:
        return to_int((await self._get(f"/datasets/{dataset_id}")).json()["data"].get("itemCount")) or 0

    async def items(self, dataset_id: str, limit: int) -> AsyncIterator[CommentItem]:
        offset = 0
        while offset < limit:
            size = min(PAGE, limit - offset)
            rows = (await self._get(
                f"/datasets/{dataset_id}/items", format="json", offset=offset, limit=size
            )).json()
            for row in rows:
                item = parse_item(row)
                if item:
                    yield item
            if len(rows) < size:
                return
            offset += len(rows)

    async def abort(self, run_id: str) -> None:
        try:
            await self.client.post(f"{API}/actor-runs/{run_id}/abort")
        except httpx.TransportError as exc:
            log.warning("Apify run to'xtatilmadi: %s", type(exc).__name__)

    async def failure_reason(self, run: RemoteRun) -> str:
        code = classify_message(run.message)
        if code:
            return code
        try:
            text = (await self._get(f"/actor-runs/{run.run_id}/log")).text[-6000:]
        except ProviderError:
            text = ""
        code = classify_message(text)
        if code:
            return code
        return "post_unavailable" if run.state == "succeeded" else "internal"
