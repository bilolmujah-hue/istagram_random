"""Lokal ishlab chiqish va testlar uchun. Natija shortcode'ga bog'liq va takrorlanadi.

Maxsus shortcode'lar: EMPTY..., PRIVATE..., CLOSED..., TIMEOUT..., NOBALANCE..., HIDDEN..., BIG..., SMALL..., SLOW...
"""

import asyncio
import random
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

from app.links import parse_link
from app.providers.base import CommentItem, ProviderError, RemoteRun

NAMES = ["dilnoza", "jasur", "madina", "sardor", "nilufar", "bekzod", "kamola", "otabek", "zarina", "aziz",
         "shahzoda", "temur", "gulnora", "ulugbek", "sevara", "farrux", "malika", "doston", "laylo", "sherzod"]
TAILS = ["", "_uz", ".tashkent", "_98", "77", ".official", "_samarqand", "x", "_art", ".design", "01", "_n"]
TEXTS = [
    "Qatnashaman! 🎉", "Zo‘r video ekan 🔥🔥", "@{a} @{b} qaranglar", "Omad hammaga 🍀", "Men ham xohlayman ❤️",
    "Juda foydali, rahmat!", "@{a} senga kerak edi-ku 😂", "Qachon e’lon qilinadi?", "Ishtirok etaman ✅",
    "Farg‘onadan salom 👋", "Birinchi marta qatnashyapman", "Hammasini bajardim, omad tilang 🙏",
    "Участвую! Спасибо за конкурс", "👏👏👏", "Shu telefonni anchadan beri orzu qilaman. Umid qilamanki, bu safar omad menga kulib boqadi!",
    "@{a} @{b} @{c} ketdik", "Bu <b>qalin</b> emas, oddiy matn", "Super 😍",
]


def generate(shortcode: str, limit: int) -> list[CommentItem]:
    rng = random.Random(shortcode)
    total = 12_400 if shortcode.startswith("BIG") else 4 if shortcode.startswith("SMALL") else 468
    if shortcode.startswith("EMPTY"):
        return []
    users = [f"{n}{t}" for n in NAMES for t in TAILS]
    users += [f"{n}{i}" for n in NAMES for i in range(100, 100 + max(0, total // 25))]
    hidden = shortcode.startswith("HIDDEN")
    now = datetime.now(UTC).replace(microsecond=0)
    result = []
    for i in range(min(total, limit)):
        likes = 0 if rng.random() < 0.55 else int(rng.paretovariate(0.9))
        if i in (7, 40) and total > 40:
            likes = 2841  # durang holati
        a, b, c = rng.sample(users, 3)
        result.append(CommentItem(
            comment_id=f"{shortcode}-{i}", username=rng.choice(users),
            text=rng.choice(TEXTS).format(a=a, b=b, c=c), likes=min(likes, 2841),
            posted_at=now - timedelta(minutes=i * 7 + 3), is_verified=rng.random() < 0.02,
            post_likes=None if hidden else 18_734, post_comments=int(total * 1.11),
        ))
    return result


class MockProvider:
    poll_interval = 0.3

    def __init__(self, delay: float = 6.0) -> None:
        self.delay = delay
        self.starts: list[str] = []
        self.aborted: list[str] = []
        self._runs: dict[str, tuple[str, float, int]] = {}

    async def close(self) -> None:
        return None

    async def start(self, url: str, limit: int) -> RemoteRun:
        code = parse_link(url).shortcode
        self.starts.append(code)
        if code.startswith("NOBALANCE"):
            raise ProviderError("apify_balance", "mock")
        run_id = f"mock-{len(self.starts)}-{code}"
        self._runs[run_id] = (code, time.monotonic(), limit)
        return RemoteRun(run_id, run_id, "running")

    async def find_started(self, url: str, since: datetime) -> RemoteRun | None:
        return None

    def _entry(self, run_id: str) -> tuple[str, float, int]:
        # Server qayta ishga tushganda ham run "davom etadi"
        return self._runs.setdefault(run_id, (run_id.split("-", 2)[2], time.monotonic(), 5000))

    async def get(self, run_id: str) -> RemoteRun:
        code, started, _ = self._entry(run_id)
        delay = 10_000 if code.startswith("TIMEOUT") else self.delay * 4 if code.startswith("SLOW") else self.delay
        if time.monotonic() - started < delay:
            return RemoteRun(run_id, run_id, "running")
        if code.startswith("PRIVATE"):
            return RemoteRun(run_id, run_id, "failed", "This post is private")
        if code.startswith("CLOSED"):
            return RemoteRun(run_id, run_id, "succeeded", "Comments are turned off")
        return RemoteRun(run_id, run_id, "succeeded")

    async def count(self, dataset_id: str) -> int:
        code, started, limit = self._entry(dataset_id)
        if code.startswith(("TIMEOUT", "PRIVATE", "CLOSED", "EMPTY")):
            return 0
        share = min(1.0, (time.monotonic() - started) / max(self.delay, 0.01))
        return int(len(generate(code, limit)) * share)

    async def items(self, dataset_id: str, limit: int) -> AsyncIterator[CommentItem]:
        code, _, run_limit = self._entry(dataset_id)
        if code.startswith(("TIMEOUT", "PRIVATE", "CLOSED")):
            return
        for item in generate(code, min(limit, run_limit)):
            yield item
        await asyncio.sleep(0)

    async def abort(self, run_id: str) -> None:
        self.aborted.append(run_id)

    async def failure_reason(self, run: RemoteRun) -> str:
        from app.providers.apify import classify_message

        return classify_message(run.message) or "no_comments"
