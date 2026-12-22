import asyncio
import io
import time
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from aiogram.exceptions import TelegramForbiddenError
from PIL import Image
from sqlalchemy import func, select, update

from app.auth import verify_init_data
from app.config import Settings, to_async_url
from app.db import Session
from app.errors import AppError
from app.main import app
from app.models import Analysis, Comment, Draw, Run
from app.providers.base import ProviderError
from app.providers.mock import MockProvider
from app.services import avatars, collector, pool, ratelimit
from app.services.cleanup import delete_old_comments
from app.services.jobs import JobManager
from tests.conftest import TOKEN, auth, init_data


async def settle():
    for _ in range(200):
        jobs = app.state.jobs
        pending = [*jobs._tasks.values(), *jobs._background, *app.state.updates]
        if not pending:
            return
        await asyncio.wait(pending, timeout=5)
        await asyncio.sleep(0)


async def draw(client, aid, mode="random", again=False, user=10, **filters):
    ratelimit._hits.clear()
    return await client.post(f"/api/analyses/{aid}/draws", json={"mode": mode, "again": again, "filters": filters},
                             headers=auth(user))


# --- kirish va egalik ---

def test_init_data():
    assert verify_init_data(init_data(5), TOKEN)["id"] == 5
    assert verify_init_data(init_data(5, signature="abc"), TOKEN)["id"] == 5
    good = init_data(5)
    for bad in ("", "x", good.replace("User5", "User6"), init_data(5, token="1:B"), init_data(5, age=90_000),
                init_data(5, age=-900), good.split("&hash=")[0], good + "&user=%7B%22id%22%3A1%7D"):
        with pytest.raises(AppError) as e:
            verify_init_data(bad, TOKEN)
        assert e.value.code == "auth"


async def test_requires_auth(client):
    for path in ("/api/me", "/api/analyses", "/api/draws", "/api/admin"):
        assert (await client.get(path)).status_code == 401
    assert (await client.get("/api/me", headers=auth(10))).json()["daily_limit"] == 5


async def test_foreign_data_is_hidden(client, analyze):
    a = await analyze("OWNED1")
    d = (await draw(client, a["id"])).json()
    h = auth(11)
    for path in (f"/api/analyses/{a['id']}", f"/api/analyses/{a['id']}/comments", f"/api/analyses/{a['id']}/top",
                 f"/api/draws/{d['id']}"):
        assert (await client.get(path, headers=h)).status_code == 404
    for path in (f"/api/analyses/{a['id']}/draws", f"/api/analyses/{a['id']}/count"):
        assert (await client.post(path, json={"mode": "random"}, headers=h)).status_code == 404
    assert (await client.post(f"/api/analyses/{a['id']}/refresh", headers=h)).status_code == 404
    assert (await client.post(f"/api/draws/{d['id']}/share", headers=h)).status_code == 404
    assert (await client.get("/api/analyses", headers=h)).json() == []
    assert (await client.get("/api/draws", headers=h)).json() == []


# --- tahlil ---

async def test_full_analysis(client, analyze):
    a = await analyze("NORMAL1")
    assert a["status"] == "done" and a["loaded_count"] == 468 and a["likes_count"] == 18734
    people = a["unique_authors"]
    assert 0 < people < 468 and a["target_users"] == 1000 and a["stop_reason"] == "exhausted" and a["owner_username"] == "mock_egasi"
    assert a["how"] == f"postning {a['days']} xil kunidan olindi" and a["days"] in (3, 4) and 0 < len(a["faces"]) <= 80
    r = (await client.get(f"/api/analyses/{a['id']}/comments?limit=100&offset={people - 18}", headers=auth(10))).json()
    assert r["total"] == people and len(r["items"]) == 18
    everyone = [c["username"] for o in range(0, people, 100) for c in (await client.get(
        f"/api/analyses/{a['id']}/comments?limit=100&offset={o}", headers=auth(10))).json()["items"]]
    assert len(everyone) == len(set(everyone)) == people  # har odam bir marta
    zero = (await client.get(f"/api/analyses/{a['id']}/comments?zero=true", headers=auth(10))).json()
    assert zero["total"] == a["zero_like_count"] and all(c["likes"] == 0 for c in zero["items"])
    new = (await client.get(f"/api/analyses/{a['id']}/comments?sort=new", headers=auth(10))).json()["items"]
    assert new == sorted(new, key=lambda c: c["posted_at"], reverse=True)
    assert (await client.get(f"/api/analyses/{a['id']}/comments?q=%25", headers=auth(10))).json()["total"] == 0


async def test_progress_shows_real_people(client, analyze):
    a = await analyze("SLOWPROGRESS", wait=False)
    seen = []
    while (now := (await client.get(f"/api/analyses/{a['id']}", headers=auth(10))).json())["status"] != "done":
        seen.append((now["collected"], len(now["faces"])))
        await asyncio.sleep(0.02)
    assert seen == sorted(seen) and any(0 < n < now["unique_authors"] for n, _ in seen)
    assert all(min(n, 1) <= faces <= min(n, 80) for n, faces in seen)


async def test_small_post_uses_real_count(client, analyze):
    a = await analyze("SMALLPOST")
    assert a["loaded_count"] == 4 and a["how"] == "postdagi ochiq kommentlardan olindi"


def test_pool_texts():
    assert pool.numbers(47_586, 1000, 1000) == "Postda 47.6K komment, tanlovda 1 000 kishi"
    assert pool.numbers(None, 40, 12) == "Tanlovda 40 kishi, qatnashdi 12"
    assert [pool.short(n) for n in (999, 4051, 47211, 10_000, 999_960, 1_096_982)] == [
        "999", "4 051", "47.2K", "10K", "1M", "1.1M"]
    assert pool.picked_from("random", 1000) == "1 000 kishi ichidan tanlandi"
    assert pool.picked_from("top_likes", 40) == "Tanlovdagi 40 kishi ichida"
    assert pool.how("days", 12) == "postning 12 xil kunidan olindi"
    assert pool.how("newest", 1) == pool.how(None, 0) == "eng yangi kommentlardan olindi"


async def test_hidden_likes(client, analyze):
    assert (await analyze("HIDDEN1"))["likes_count"] is None


async def test_big_post(client, analyze):
    a = await analyze("BIGPOST")
    assert a["unique_authors"] >= 1000 and a["comments_count"] == 13764 and a["stop_reason"] == "target"
    d = (await draw(client, a["id"])).json()
    assert d["people"] == d["participants"] == a["unique_authors"] and d["how"] == a["how"] and len(d["reel"]) == 80
    assert set(d["reel"][0]) == {"username", "avatar"}


async def test_one_person_1000_comments_end_to_end(client, analyze):
    a = await analyze("SPAMPOST")
    assert a["loaded_count"] == 1009 and a["unique_authors"] == 10
    seen = [(await draw(client, a["id"], again=True)).json()["winners"][0]["username"] for _ in range(10)]
    assert len(set(seen)) == 10
    assert (await draw(client, a["id"], again=True)).json()["code"] == "all_drawn"
    assert (await draw(client, a["id"], unique_people=False)).json()["participants"] == 10  # o'chirib bo'lmaydi
    top = (await client.get(f"/api/analyses/{a['id']}/top", headers=auth(10))).json()["items"]
    assert len(top) == len({c["username"] for c in top}) == 10


@pytest.mark.parametrize("code,error", [
    ("EMPTY1", "no_comments"), ("PRIVATE1", "post_unavailable"), ("CLOSED1", "comments_disabled"),
    ("NOBALANCE1", "apify_balance"),
])
async def test_failures(client, analyze, code, error):
    a = await analyze(code)
    assert a["status"] == "failed" and a["error"]["code"] == error and a["error"]["message"]
    assert (await client.get("/api/me", headers=auth(10))).json()["used_today"] == 0  # bepul xato limitdan yechilmaydi
    await settle()
    assert bool([t for t in app.state.sent.texts(1) if "balansi" in t]) == (error == "apify_balance")


async def test_timeout_aborts_run(client, analyze, monkeypatch):
    app.state.jobs.settings = Settings(run_timeout_seconds=9)
    monkeypatch.setattr(collector, "MARGIN", 0.02)
    a = await analyze("TIMEOUT1")
    assert a["error"]["code"] == "timeout" and len(app.state.jobs.provider.aborted) == 1


async def test_cache_and_single_run(client, analyze):
    starts = app.state.jobs.provider.starts
    first, second = await asyncio.gather(analyze("SAME1", 10, False), analyze("SAME1", 11, False))
    assert first["id"] != second["id"]
    await settle()
    await analyze("SAME1", 12)
    once = len(starts)
    assert app.state.jobs.provider.queries[0].exclude == () and [q.exclude for q in app.state.jobs.provider.queries].count(()) <= 2
    assert (await client.get("/api/me", headers=auth(12))).json()["used_today"] == 0
    r = await client.post(f"/api/analyses/{first['id']}/refresh", headers=auth(10))
    assert r.json()["id"] != first["id"]
    await settle()
    assert len(starts) == once * 2
    assert (await client.get("/api/me", headers=auth(10))).json()["used_today"] == 2


async def test_cache_expires(client, analyze):
    await analyze("OLDER1")
    once = len(app.state.jobs.provider.starts)
    async with Session() as s:
        await s.execute(update(Run).values(finished_at=datetime.now(UTC) - timedelta(minutes=31)))
        await s.commit()
    await analyze("OLDER1")
    assert len(app.state.jobs.provider.starts) == once * 2


async def test_user_limit_under_race(client):
    urls = [f"https://instagram.com/p/RACE{i}x/" for i in range(9)]
    rs = await asyncio.gather(*[client.post("/api/analyses", json={"url": u}, headers=auth(10)) for u in urls])
    assert sorted(r.status_code for r in rs) == [200] * 5 + [429] * 4
    assert {r.json()["code"] for r in rs if r.status_code == 429} == {"user_limit"}


async def test_global_limit(client, analyze):
    limits = {"target_users": 1000, "max_paid_comments": 1500, "daily_limit_per_user": 5, "daily_limit_global": 1}
    assert (await client.put("/api/admin/limits", json=limits, headers=auth(1))).status_code == 200
    await analyze("GLOB1")
    r = await client.post("/api/analyses", json={"url": "https://instagram.com/p/GLOB2/"}, headers=auth(11))
    assert r.json()["code"] == "global_limit"


# --- pullik run ikkilanmasligi ---

async def make_run(client, code, **values):
    await client.get("/api/me", headers=auth(10))
    async with Session() as s:
        run = Run(id=uuid.uuid4(), shortcode=code, url=f"https://www.instagram.com/p/{code}/", requested_by=10,
                  target_users=1000, max_comments=100, **values)
        s.add(run)
        await s.flush()
        s.add(Analysis(id=uuid.uuid4(), user_id=10, run_id=run.id))
        await s.commit()
    return run.id


async def reload(run_id):
    async with Session() as s:
        return await s.get(Run, run_id)


async def test_resume_uses_saved_run_id(client):
    parts = [{"lane": "newest", "limit": 100, "id": "mock-9-SMALLRESUME", "dataset": "mock-9-SMALLRESUME"}]
    rid = await make_run(client, "SMALLRESUME", status="collecting", parts=parts, start_attempted_at=datetime.now(UTC),
                         worker="olgan-jarayon", heartbeat_at=datetime.now(UTC) - timedelta(minutes=1))
    assert await app.state.jobs.resume() == 1
    await settle()
    run = await reload(rid)
    assert run.status == "done" and run.loaded_count == 4 and run.parts[0] == parts[0]
    assert any("tayyor" in t for t in app.state.sent.texts(10))


async def test_unknown_start_is_charged_to_budget(client):
    """Server start bilan javob orasida o'chgan: o'sha pul ketgan deb hisoblanadi."""
    rid = await make_run(client, "LOST1", start_attempted_at=datetime.now(UTC), parts=[{"lane": "newest", "limit": 100}])
    await app.state.jobs.resume()
    await settle()
    run = await reload(rid)
    assert run.status == "failed" and app.state.jobs.provider.starts == []


async def test_budget_survives_restart(client):
    rid = await make_run(client, "BIGHALF", start_attempted_at=datetime.now(UTC), parts=[{"lane": "newest", "limit": 70}])
    await app.state.jobs.resume()
    await settle()
    run = await reload(rid)
    assert run.status == "done" and run.paid_count == 100 and sum(q.limit for q in app.state.jobs.provider.queries) <= 30


async def test_total_time_includes_restarts(client):
    rid = await make_run(client, "OLDSTART", start_attempted_at=datetime.now(UTC) - timedelta(minutes=6))
    await app.state.jobs.resume()
    await settle()
    run = await reload(rid)
    assert (run.status, run.error_code) == ("failed", "timeout") and app.state.jobs.provider.starts == []


async def test_two_processes_share_one_run(client):
    rid = await make_run(client, "TWIN1")
    jobs = app.state.jobs
    other = JobManager(jobs.provider, jobs.settings, app.state.telegram)
    other.lease_poll = 0.02
    jobs.spawn(rid)
    other.spawn(rid)
    await asyncio.gather(settle(), other.wait(rid))
    run = await reload(rid)
    assert run.status == "done" and sum(q.limit for q in jobs.provider.queries) <= 100
    async with Session() as s:
        assert await s.scalar(select(func.count()).select_from(Comment)) == run.loaded_count <= 100


async def test_likes_from_backup_and_fallback(client, monkeypatch):
    jobs = app.state.jobs
    jobs.backup = MockProvider(0.02)
    jobs.backup.poll_interval, jobs.backup.cost_per_1000 = 0.01, 0.4
    hide = jobs.provider.items

    async def no_likes(dataset, offset):
        items, read = await hide(dataset, offset)
        return [replace(i, post_likes=None) for i in items], read

    monkeypatch.setattr(jobs.provider, "items", no_likes)
    rid = await make_run(client, "SMALLLIKES")
    await jobs.resume()
    await settle()
    run = await reload(rid)
    assert run.likes_count == 18734 and [q.limit for q in jobs.backup.queries] == [1]
    assert run.cost_usd == pytest.approx(run.paid_count * 0.00025 + 0.0014)

    async def gone(query, timeout):  # noqa: ASYNC109
        raise ProviderError("apify_config", "actor-not-found")

    monkeypatch.setattr(jobs.provider, "start", gone)
    rid = await make_run(client, "BIGFALLBACK")
    await jobs.resume()
    await settle()
    run = await reload(rid)
    assert run.status == "done" and run.method == "newest" and run.loaded_count == 62  # 100 * 0.25 / 0.40
    assert run.cost_usd <= 100 * 0.00025 + 0.0014 + 1e-9


# --- tanlov ---

async def test_again_attempts_and_exhaustion(client, analyze):
    a = await analyze("SMALL1")
    seen = []
    people = a["unique_authors"]
    for i in range(people):
        d = (await draw(client, a["id"], again=i > 0)).json()
        assert d["attempt"] == i + 1 and d["participants"] == people - i
        seen.append(d["winners"][0]["username"])
    assert len(set(seen)) == people
    assert (await draw(client, a["id"], again=True)).json()["code"] == "all_drawn"
    assert (await draw(client, a["id"])).json()["attempt"] == people + 1  # boshidan boshlash ham sanaladi
    first = (await client.get("/api/draws?limit=100", headers=auth(10))).json()[-1]
    public = (await client.get(f"/api/public/draws/{first['id']}")).json()
    assert public["attempt"] == 1 and public["total_attempts"] == people + 1 and public["analysis_id"] is None


async def test_parallel_draws_get_distinct_attempts(client, analyze):
    a = await analyze("PARALLEL1")
    rs = await asyncio.gather(*[draw(client, a["id"], again=True) for _ in range(8)])
    assert sorted(r.json()["attempt"] for r in rs) == list(range(1, 9))
    assert len({r.json()["winners"][0]["username"] for r in rs}) == 8


async def test_top_and_zero_modes(client, analyze):
    a = await analyze("MODES1")
    top = (await client.get(f"/api/analyses/{a['id']}/top", headers=auth(10))).json()
    assert top["is_tie"] and len(top["items"]) == 10 and top["items"][0]["posted_at"] < top["items"][1]["posted_at"]
    d1, d2 = (await draw(client, a["id"], "top_likes")).json(), (await draw(client, a["id"], "top_likes")).json()
    assert d1["id"] == d2["id"] and d1["is_tie"]
    assert d1["winners"][0]["comment_id"] == top["items"][0]["comment_id"]
    z = (await draw(client, a["id"], "zero_likes", winners=10)).json()
    assert all(w["likes"] == 0 for w in z["winners"]) and z["participants"] == a["zero_like_count"]


async def test_count_matches_draw(client, analyze):
    a = await analyze("COUNT1")
    body = {"mode": "random", "filters": {"min_mentions": 2, "keywords": ["ketdik"]}}
    c = (await client.post(f"/api/analyses/{a['id']}/count", json=body, headers=auth(10))).json()
    d = (await draw(client, a["id"], **body["filters"])).json()
    assert 0 < c["people"] == d["participants"] and c["comments"] == d["eligible_comments"]
    assert (await draw(client, a["id"], winners=11)).status_code == 422


async def test_draw_has_no_edit_endpoints(client, analyze):
    d = (await draw(client, (await analyze("LOCKED1"))["id"])).json()
    for method in ("DELETE", "PUT", "PATCH"):
        assert (await client.request(method, f"/api/draws/{d['id']}", headers=auth(10))).status_code == 405


async def test_cleanup_keeps_draws(client, analyze):
    a = await analyze("CLEAN1")
    d = (await draw(client, a["id"])).json()
    async with Session() as s:
        await s.execute(update(Run).values(finished_at=datetime.now(UTC) - timedelta(days=8)))
        await s.commit()
    assert await delete_old_comments() == 1 and await delete_old_comments() == 0
    async with Session() as s:
        assert await s.scalar(select(func.count()).select_from(Comment)) == 0
        assert await s.scalar(select(func.count()).select_from(Draw)) == 1
    assert (await draw(client, a["id"])).json()["code"] == "expired"
    assert (await client.get(f"/api/public/draws/{d['id']}")).json()["winners"] == d["winners"]


# --- bot, ulashish, admin ---

def message(text, user=10):
    return {"update_id": 1, "message": {
        "message_id": 1, "date": int(time.time()), "chat": {"id": user, "type": "private"}, "text": text,
        "from": {"id": user, "is_bot": False, "first_name": "<b>Ali</b>"}}}


async def post_update(client, text, user=10, secret="test-webhook-secret-123"):
    r = await client.post("/telegram/webhook", json=message(text, user),
                          headers={"X-Telegram-Bot-Api-Secret-Token": secret})
    await settle()
    return r.status_code


async def test_bot_flow(client):
    assert await post_update(client, "/start", secret="notogri") == 403
    assert app.state.sent.calls == []
    assert await post_update(client, "/start") == 200
    assert "&lt;b&gt;Ali" in app.state.sent.texts(10)[0]
    await post_update(client, "https://www.instagram.com/reel/BOTLINK/?igsh=1")
    texts = app.state.sent.texts(10)
    assert "yig‘ilmoqda" in texts[1] and "Kommentlar tayyor" in texts[2] and len(texts) == 3
    button = app.state.sent.calls[-1].reply_markup.inline_keyboard[0][0]
    assert button.web_app.url.startswith("http://test/a/")
    await post_update(client, "https://www.instagram.com/ali/")
    assert "profil" in app.state.sent.texts(10)[-1]


async def test_app_user_notified_only_if_away(client, analyze):
    app.state.telegram.view_grace = 0.3
    await analyze("VIEWED1")
    await analyze("AWAY1", wait=False)
    await settle()
    assert len(app.state.sent.texts(10)) == 1


async def test_share(client, analyze):
    d = (await draw(client, (await analyze("SHARE1"))["id"], winners=3)).json()
    app.state.sent.calls.clear()
    assert (await client.post(f"/api/draws/{d['id']}/share", headers=auth(10))).json() == {"ok": True}
    call = app.state.sent.calls[0]
    assert call.chat_id == 10 and d["public_url"] in call.caption
    assert f"{d['people']} kishi ichidan tanlandi, {d['how']}" in call.caption
    assert Image.open(io.BytesIO(call.photo.data)).size == (1080, 1920)
    app.state.sent.error = TelegramForbiddenError(method=call, message="blocked")
    assert (await client.post(f"/api/draws/{d['id']}/share", headers=auth(10))).json()["code"] == "bot_blocked"


async def test_admin(client, analyze):
    await analyze("ADMIN1")
    await analyze("PRIVATE2")
    assert (await client.get("/api/admin", headers=auth(10))).status_code == 403
    o = (await client.get("/api/admin", headers=auth(1))).json()
    assert o["runs_today"] == 2 and o["failed_today"] == 1 and 0.468 * 0.25 <= o["cost_today"] <= 1.5 * 0.25
    assert o["errors"][0]["code"] == "post_unavailable"
    users = (await client.get("/api/admin/users?q=user10", headers=auth(1))).json()
    assert users[0]["runs_total"] == 2
    zero = {"target_users": 1000, "max_paid_comments": 0, "daily_limit_per_user": 5, "daily_limit_global": 1}
    assert (await client.put("/api/admin/limits", json=zero, headers=auth(1))).status_code == 422
    assert (await client.patch("/api/admin/users/10", json={"is_blocked": True}, headers=auth(10))).status_code == 403
    await client.patch("/api/admin/users/10", json={"is_blocked": True}, headers=auth(1))
    assert (await client.get("/api/me", headers=auth(10))).json()["code"] == "blocked"
    assert await post_update(client, "/start") == 200
    assert "bloklangan" in app.state.sent.texts(10)[-1]
    r = await client.patch("/api/admin/users/10", json={"is_blocked": False, "daily_limit": 1}, headers=auth(1))
    assert r.json()["daily_limit"] == 1
    r = await client.post("/api/analyses", json={"url": "https://instagram.com/p/ADM22/"}, headers=auth(10))
    assert r.json()["code"] == "user_limit"
    assert (await client.patch("/api/admin/users/1", json={"is_blocked": True}, headers=auth(1))).status_code == 422


# --- xavfsizlik ---

def test_avatar_hosts():
    assert avatars.host_allowed("https://scontent-fra3-1.cdninstagram.com/v/a.jpg?x=1")
    assert avatars.host_allowed("https://instagram.ftas1-1.fna.fbcdn.net/a.jpg")
    for bad in ("http://a.cdninstagram.com/x", "https://cdninstagram.com.evil.com/x", "https://evilfbcdn.net/x",
                "https://127.0.0.1/x", "https://a.fbcdn.net:8080/x", "https://a.fbcdn.net@evil.com/x", "file:///etc"):
        assert not avatars.host_allowed(bad)


async def test_avatar_proxy(client, monkeypatch):
    import httpx

    url = "https://a.cdninstagram.com/x.jpg"
    assert (await client.get("/api/avatar", params={"u": url, "s": "x"})).status_code == 404
    service = app.state.avatars
    answer = {}
    service.client = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(**answer)))

    async def get():
        return (await client.get(avatars.proxied(url))).status_code

    answer.update(status_code=200, headers={"content-type": "image/jpeg"}, content=b"img")
    monkeypatch.setattr(service, "_public_host", lambda h: asyncio.sleep(0, False))
    assert await get() == 404  # ichki IP
    monkeypatch.setattr(service, "_public_host", lambda h: asyncio.sleep(0, True))
    assert await get() == 200
    answer.update(content=b"x" * (avatars.MAX_BYTES + 1))
    assert await get() == 404
    answer.update(content=b"<svg>", headers={"content-type": "image/svg+xml"})
    assert await get() == 404
    answer.update(status_code=302, headers={"location": "http://169.254.169.254/"}, content=b"")
    assert await get() == 404


def test_config_guards():
    with pytest.raises(RuntimeError):
        Settings(provider="mock", environment="production", webhook_secret="x" * 32).check()
    with pytest.raises(RuntimeError):
        Settings(provider="apify", railway_environment_name="production", webhook_secret="").check()
    with pytest.raises(ValueError):
        Settings(max_paid_comments=0)
    assert to_async_url("postgres://u:p@h/d") == "postgresql+asyncpg://u:p@h/d"
    assert Settings(webapp_url="x.up.railway.app/").webapp_url == "https://x.up.railway.app"


async def test_health_and_headers(client):
    r = await client.get("/health")
    assert r.status_code == 200 and r.json()["database"]
    assert "frame-ancestors" in r.headers["content-security-policy"]
    assert (await client.get("/api/yoq")).status_code == 404
    assert (await client.get("/..%2f..%2fapp/config.py")).status_code in (200, 404, 503)
    assert "bot_token" not in (await client.get("/..%2f..%2fapp/config.py")).text
