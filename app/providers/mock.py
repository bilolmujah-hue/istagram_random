"""Lokal ishlab chiqish va testlar uchun. Natija shortcode'ga bog'liq va takrorlanadi.

Maxsus shortcode'lar: EMPTY..., PRIVATE..., CLOSED..., TIMEOUT..., NOBALANCE..., HIDDEN...,
BIG..., SMALL..., SLOW..., SPAM... (bitta odam 1000 marta yozgan, yana 9 kishi bittadan)
"""

import random
import time
import zlib
from datetime import UTC, datetime, timedelta

from app.links import parse_link
from app.providers.base import CommentItem, ProviderError, Query, RemoteRun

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


def generate(shortcode: str) -> list[CommentItem]:
    rng = random.Random(shortcode)
    total = 12_400 if shortcode.startswith("BIG") else 4 if shortcode.startswith("SMALL") else 468
    if shortcode.startswith("SPAM"):
        total = 1009
    if shortcode.startswith("EMPTY"):
        return []
    users = [f"{n}{t}" for n in NAMES for t in TAILS]
    users += [f"{n}{i}" for n in NAMES for i in range(100, 100 + max(0, total // 25))]
    hidden = shortcode.startswith("HIDDEN")
    now = datetime.now(UTC).replace(microsecond=0)
    result = []
    for i in range(total):
        likes = 0 if rng.random() < 0.55 else int(rng.paretovariate(0.9))
        if i in (7, 40) and total > 40:
            likes = 2841  # durang holati
        a, b, c = rng.sample(users, 3)
        username = rng.choice(users)
        if shortcode.startswith("SPAM"):
            username = users[i // 100] if i % 100 == 50 and i < 900 else "spamchi"
        result.append(CommentItem(
            comment_id=f"{shortcode}-{i}", username=username, owner_id=str(zlib.crc32(username.encode())),
            text=rng.choice(TEXTS).format(a=a, b=b, c=c), likes=min(likes, 2841),
            posted_at=now - timedelta(minutes=i * 7 + 3), is_verified=rng.random() < 0.02,
            post_owner="mock_egasi", post_likes=None if hidden else 18_734, post_comments=int(total * 1.11),
        ))
    return result


class MockProvider:
    poll_interval = 0.3
    cost_per_1000 = 0.25

    def __init__(self, delay: float = 6.0) -> None:
        self.delay = delay
        self.starts: list[str] = []
        self.queries: list[Query] = []
        self.aborted: list[str] = []
        self._posts: dict[str, list[CommentItem]] = {}
        self._runs: dict[str, tuple[str, float, list[CommentItem]]] = {}

    async def close(self) -> None:
        return None

    def _post(self, code: str) -> list[CommentItem]:
        if code not in self._posts:
            self._posts[code] = generate(code)
        return self._posts[code]

    def born(self, url: str) -> datetime | None:
        post = self._post(parse_link(url).shortcode)
        return post[-1].posted_at if post else None

    async def start(self, query: Query, timeout: int) -> RemoteRun:  # noqa: ASYNC109
        code = parse_link(query.url).shortcode
        self.starts.append(code)
        self.queries.append(query)
        if code.startswith("NOBALANCE"):
            raise ProviderError("apify_balance", "mock")
        known = set(query.exclude)
        rows = [
            c for c in self._post(code)
            if c.username not in known and c.posted_at
            and (not query.newer or c.posted_at >= query.newer) and (not query.older or c.posted_at <= query.older)
        ][: query.limit]
        run_id = f"mock-{len(self.starts)}-{code}"
        self._runs[run_id] = (code, time.monotonic(), rows)
        return RemoteRun(run_id, run_id, "running")

    def _entry(self, run_id: str) -> tuple[str, float, list[CommentItem]]:
        # Server qayta ishga tushganda ham run "davom etadi"
        code = run_id.split("-", 2)[2]
        return self._runs.setdefault(run_id, (code, time.monotonic(), self._post(code)))

    def _delay(self, code: str) -> float:
        return 10_000 if code.startswith("TIMEOUT") else self.delay * 4 if code.startswith("SLOW") else self.delay

    async def get(self, run_id: str) -> RemoteRun:
        code, started, _ = self._entry(run_id)
        if time.monotonic() - started < self._delay(code) and run_id not in self.aborted:
            return RemoteRun(run_id, run_id, "running")
        if code.startswith("PRIVATE"):
            return RemoteRun(run_id, run_id, "failed", "This post is private")
        if code.startswith("CLOSED"):
            return RemoteRun(run_id, run_id, "succeeded", "Comments are turned off")
        return RemoteRun(run_id, run_id, "succeeded")

    async def items(self, dataset_id: str, offset: int) -> tuple[list[CommentItem], int]:
        code, started, rows = self._entry(dataset_id)
        if code.startswith(("PRIVATE", "CLOSED")):
            return [], 0
        share = min(1.0, (time.monotonic() - started) / max(self._delay(code), 0.01))
        found = rows[offset : int(len(rows) * share)]
        return found, len(found)

    async def abort(self, run_id: str) -> None:
        self.aborted.append(run_id)

    async def failure_reason(self, run: RemoteRun) -> str:
        from app.providers.apify import classify_message

        return classify_message(run.message) or "no_comments"
