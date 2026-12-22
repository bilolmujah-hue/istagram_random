import time
from collections import defaultdict, deque

from app.errors import AppError

_hits: dict[tuple[str, int], deque[float]] = defaultdict(deque)


def throttle(action: str, user_id: int, limit: int, seconds: float = 60) -> None:
    """Bitta replica uchun xotiradagi oddiy tezlik cheklovi."""
    now = time.monotonic()
    hits = _hits[(action, user_id)]
    while hits and hits[0] < now - seconds:
        hits.popleft()
    if len(hits) >= limit:
        raise AppError("too_fast")
    hits.append(now)
    if len(_hits) > 5000:
        for key in [k for k, v in _hits.items() if not v or v[-1] < now - seconds]:
            del _hits[key]
