"""1000 xil odam yig'ish: adolat, pul va vaqt chegarasi."""

import asyncio
import time
from collections import Counter
from datetime import UTC, datetime, timedelta

import pytest

from app.providers.base import CommentItem, ProviderError, RemoteRun
from app.providers.mock import MockProvider
from app.services import collector as module
from app.services.collector import Collector
from app.services.selection import Entry, Filters, pick

URL = "https://www.instagram.com/reel/{}/"


@pytest.fixture
def provider():
    p = MockProvider(0.03)
    p.poll_interval = 0.01
    return p


async def collect(provider, code, target=1000, budget=1500, seconds=100, **kw):
    c = Collector(provider, URL.format(code), target, budget, seconds, **kw)
    return c, await c.run()


def comment(i, user, owner=None, total=50_000, age_minutes=0):
    return CommentItem(f"c{i}", user, "salom", 0, datetime.now(UTC) - timedelta(minutes=age_minutes),
                       owner_id=owner, post_comments=total)


async def test_reaches_1000_people_from_whole_period(provider):
    c, r = await collect(provider, "BIGPOST1")
    assert r.people >= 1000 and r.stop == "target" and r.paid <= 1500
    assert len({i.owner_id for i in r.items}) == r.people
    assert r.method == "days" and r.days >= 9
    assert (datetime.now(UTC) - min(i.posted_at for i in r.items)) > timedelta(days=40)  # post 60 kunlik
    ages = Counter((datetime.now(UTC) - i.posted_at) > timedelta(days=15) for i in r.items)
    assert ages[True] > 200 and ages[False] > 200
    # Ko'rilgan odamlar keyingi so'rovlarda chiqarib tashlanadi
    assert provider.queries[0].exclude == () and len(provider.queries[-1].exclude) > 50
    assert provider.queries[-1].limit > 0


async def test_one_person_wrote_1000_comments(provider):
    c, r = await collect(provider, "SPAMPOST1")
    people = Counter(i.username for i in r.items)
    assert r.people == len(people) == 10 and people["spamchi"] == 1000 and r.stop == "exhausted"
    entries = [Entry(i.comment_id, i.username, i.text, i.likes, i.posted_at, owner_id=i.owner_id) for i in r.items]
    wins = Counter(pick(entries, Filters()).winners[0].username for _ in range(5000))
    assert len(wins) == 10 and all(380 < n < 620 for n in wins.values())  # har biriga ~500


async def test_spammer_does_not_eat_the_budget(provider, monkeypatch):
    """Katta postda bitta odam ketma-ket yozgan: bir marta tanib olinadi va keyin pul sarflanmaydi."""
    post = [comment(i, "spamchi" if i % 5 else f"u{i}", age_minutes=i) for i in range(4000)]
    monkeypatch.setattr(provider, "_post", lambda code: post)
    c, r = await collect(provider, "WARPOST1", target=400, budget=600)
    assert r.people >= 400 and r.paid <= 600
    assert sum(i.username == "spamchi" for i in r.items) < 150


async def test_crowded_post_moves_on_from_where_it_stopped(provider, monkeypatch):
    """Har 100 kommentda yangi spamchi: so'rovlar boshidan emas, to'xtagan joyidan davom etadi."""
    post = [comment(i, f"u{i}" if i % 10 == 0 else f"spam{i // 100}", age_minutes=i * 5) for i in range(6000)]
    monkeypatch.setattr(provider, "_post", lambda code: post)
    c, r = await collect(provider, "WARPOST2", budget=1200)
    assert r.paid <= 1200 and r.people > 150 and r.days >= 3
    newest = [q.older for q in provider.queries if q.older is None or q.older > datetime.now(UTC) - timedelta(minutes=100)]
    assert newest.count(None) == 1  # tepadan faqat bir marta


async def test_fewer_than_target(provider):
    c, r = await collect(provider, "NORMALPOST1")
    assert r.people == len({i.owner_id for i in r.items}) < 468 and len(r.items) == 468
    assert r.stop == "exhausted" and r.paid <= 1500


@pytest.mark.parametrize("budget", [1, 30, 61, 250])
async def test_never_pays_over_budget(provider, budget):
    c, r = await collect(provider, "BIGPOST2", budget=budget)
    assert r.paid <= budget and len(r.items) <= budget and r.people > 0
    assert sum(len(rows) for _, _, rows in provider._runs.values()) <= budget  # actor bergan jami qator
    assert r.stop == "budget"


async def test_time_limit_keeps_what_was_found(provider, monkeypatch):
    monkeypatch.setattr(module, "MARGIN", 0.02)
    provider.delay = 5  # so'rov 5 soniya davom etadi, vaqt esa 0.6
    began = time.monotonic()
    c, r = await collect(provider, "BIGPOST3", seconds=0.6)
    assert time.monotonic() - began < 2
    assert r.stop == "time" and 0 < r.people < 1000 and provider.aborted  # ochiq run pul sarflab qolmaydi


async def test_same_person_without_id_and_renamed(provider, monkeypatch):
    post = [comment(1, "ali", "7", 4), comment(2, "ali", None, 4), comment(3, "ali_new", "7", 4), comment(4, "vali", None, 4)]
    monkeypatch.setattr(provider, "_post", lambda code: post)
    c, r = await collect(provider, "IDSPOST1")
    assert r.people == 2 and len({i.owner_id or i.username for i in r.items}) == 2


async def test_lost_answer_counts_as_paid(provider, monkeypatch):
    real, calls = provider.start, []

    async def start(query, timeout):  # noqa: ASYNC109
        calls.append(query.limit)
        if len(calls) == 1:
            raise ProviderError("network", "ReadTimeout", ambiguous=True)
        return await real(query, timeout)

    monkeypatch.setattr(provider, "start", start)
    c, r = await collect(provider, "BIGPOST4", budget=200)
    assert sum(calls) <= 200 and r.paid <= 200 and r.people > 0


async def test_busy_waits_and_balance_stops(provider, monkeypatch):
    real, calls = provider.start, []

    async def busy(query, timeout):  # noqa: ASYNC109
        calls.append(1)
        if len(calls) < 3:
            raise ProviderError("busy", "concurrent-runs-limit-exceeded")
        return await real(query, timeout)

    monkeypatch.setattr(provider, "start", busy)
    c, r = await collect(provider, "SMALLPOST1")
    assert r.people > 0 and len(calls) >= 3

    async def broke(query, timeout):  # noqa: ASYNC109
        raise ProviderError("apify_balance", "x")

    monkeypatch.setattr(provider, "start", broke)
    c, r = await collect(provider, "SMALLPOST2")
    assert not r.items and c.error.code == "apify_balance"


async def test_early_end_of_list_is_not_trusted(provider, monkeypatch):
    """Instagram katta postda ro'yxatni erta uzib qo'yadi: 46 ta o'qib "tugadi" degan javob haqiqiy oxir emas."""
    real, cut = provider.start, [False]

    async def start(query, timeout):  # noqa: ASYNC109
        run = await real(query, timeout)
        if query.exclude and not cut[0]:
            cut[0] = True
            code, at, _ = provider._runs[run.run_id]
            provider._runs[run.run_id] = (code, at, [])
        return run

    monkeypatch.setattr(provider, "start", start)
    c, r = await collect(provider, "BIGPOST5")
    assert cut[0] and r.people >= 1000


async def test_resume_reads_paid_runs_again_without_paying(provider):
    parts = []
    c, first = await collect(provider, "BIGPOST6", target=100, budget=300, parts=parts)
    starts = len(provider.starts)
    assert all(p.get("id") for p in parts)
    c, again = await collect(provider, "BIGPOST6", target=100, budget=300, parts=parts)
    assert again.people >= 100 and len(provider.starts) == starts and again.paid == first.paid


async def test_people_are_reported_as_they_arrive(provider):
    seen, names = [], []

    async def on_people(count, fresh):
        seen.append(count)
        names.extend(i.username for i in fresh)

    c, r = await collect(provider, "BIGPOST7", target=300, on_people=on_people)
    assert seen == sorted(seen) and seen[-1] == r.people and len(seen) > 3
    assert len(names) == len(set(names)) == r.people


async def test_cancel_stops_workers(provider):
    provider.delay = 5
    task = asyncio.create_task(collect(provider, "BIGPOST8"))
    await asyncio.sleep(0.1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert isinstance(await provider.get("mock-1-BIGPOST8"), RemoteRun)
