import json
from datetime import UTC, datetime

import httpx
import pytest
import respx

from app.providers.apify import API, ApifyProvider, classify_message, parse_item, shortcode_date
from app.providers.base import ProviderError, Query, RemoteRun

ACTOR = "luzivanlt~instagram-comments-scraper"
RUNS = f"{API}/acts/{ACTOR}/runs"
URL = "https://www.instagram.com/reel/DUrk3XbjO-4/"
ROW = {
    "commentId": "17949155040332933", "text": "Salom", "timestamp": "2026-10-04T17:15:06.000Z", "likesCount": 3,
    "ownerUsername": "Jul14n.v1b3", "ownerId": "20", "ownerIsVerified": True,
    "ownerProfilePicUrl": "https://scontent.cdninstagram.com/p.jpg", "postUrl": URL,
    "postCommentsCount": 4052, "postLikesCount": 1099990,
}


@pytest.fixture
async def apify():
    p = ApifyProvider("SECRET-TOKEN", "luzivanlt/instagram-comments-scraper", retry_delay=0)
    yield p
    await p.close()


def test_parse_item():
    item = parse_item(ROW)
    assert item.username == "jul14n.v1b3" and item.likes == 3 and item.is_verified
    assert item.posted_at == datetime(2026, 10, 4, 17, 15, 6, tzinfo=UTC)
    assert item.post_likes == 1099990 and item.owner_id == "20"
    new = {**ROW, "id": "5", "postOwnerUsername": "Egasi"}
    del new["commentId"], new["postLikesCount"]
    item = parse_item(new)
    assert (item.comment_id, item.post_owner, item.post_likes) == ("5", "egasi", None)
    assert parse_item({"type": "status", "message": "no comments"}) is None


@pytest.mark.parametrize("value", [None, "", -1])
def test_hidden_likes_is_none_not_zero(value):
    assert parse_item({**ROW, "postLikesCount": value}).post_likes is None


def test_parse_item_tolerates_gaps():
    assert parse_item({"error": "x"}) is None
    item = parse_item({"commentId": 1, "ownerUsername": "a", "timestamp": "buzuq"})
    assert item.text == "" and item.posted_at is None and item.likes == 0


def test_post_date_from_shortcode():
    assert shortcode_date("Df1nDHnx371") == datetime(2026, 11, 17, 9, 28, 52, 904000, tzinfo=UTC)
    assert shortcode_date("zzzzzzzzzzz") is None and shortcode_date("A") is None


@respx.mock
async def test_start_backup_actor(apify):
    route = respx.post(RUNS).respond(201, json={"data": {"id": "r1", "status": "READY", "defaultDatasetId": "d1"}})
    assert await apify.start(Query(URL, 50), 60) == RemoteRun("r1", "d1", "running")
    request = route.calls[0].request
    assert json.loads(request.content) == {"postUrls": URL, "maxCommentsPerPost": 50}
    assert request.headers["authorization"] == "Bearer SECRET-TOKEN" and "SECRET" not in str(request.url)
    assert request.url.params["timeout"] == "60" and float(request.url.params["maxTotalChargeUsd"]) > 0


@respx.mock
async def test_start_main_actor():
    p = ApifyProvider("T", "laptime/instagram-comments-scraper")
    route = respx.post(f"{API}/acts/laptime~instagram-comments-scraper/runs").respond(
        201, json={"data": {"id": "r1", "status": "READY", "defaultDatasetId": "d1"}})
    old, new = datetime(2026, 11, 1, tzinfo=UTC), datetime(2026, 12, 1, 5, tzinfo=UTC)
    await p.start(Query(URL, 40, old, new, ("a", "b")), 90)
    data = json.loads(route.calls[0].request.content)
    assert data == {
        "directUrls": [URL], "resultsLimit": 40, "sortBy": "newest", "telemetry": False, "maxCommentsToScan": 100_000,
        "newerThan": "2026-11-01T00:00:00Z", "olderThan": "2026-12-01T05:00:00Z", "excludeUsernames": ["a", "b"],
    }
    assert not {"instagramCookies", "includeNestedComments"} & set(data)
    await p.close()


async def test_zero_limit_is_refused(apify):
    with pytest.raises(ValueError):
        await apify.start(Query(URL, 0), 60)


@respx.mock
@pytest.mark.parametrize("status,body,code,ambiguous", [
    (402, {"error": {"type": "not-enough-usage-to-run-paid-actor", "message": "x"}}, "apify_balance", False),
    (403, {"error": {"type": "x", "message": "Monthly usage hard limit exceeded"}}, "apify_balance", False),
    (402, {"error": {"type": "concurrent-runs-limit-exceeded", "message": "x"}}, "busy", False),
    (401, {"error": {"type": "token-not-valid"}}, "apify_config", False),
    (502, {}, "network", True),
])
async def test_start_errors(apify, status, body, code, ambiguous):
    route = respx.post(RUNS).respond(status, json=body)
    with pytest.raises(ProviderError) as e:
        await apify.start(Query(URL, 50), 60)
    assert (e.value.code, e.value.ambiguous, route.call_count) == (code, ambiguous, 1)


@respx.mock
async def test_lost_response_is_ambiguous(apify):
    respx.post(RUNS).mock(side_effect=httpx.ReadTimeout("x"))
    with pytest.raises(ProviderError) as e:
        await apify.start(Query(URL, 50), 60)
    assert e.value.ambiguous


@respx.mock
async def test_reads_retry(apify):
    respx.get(f"{API}/actor-runs/r1").mock(side_effect=[
        httpx.ConnectError("x"), httpx.Response(500), httpx.Response(429),
        httpx.Response(200, json={"data": {"id": "r1", "status": "TIMED-OUT"}}),
    ])
    assert (await apify.get("r1")).state == "timed_out"


@respx.mock
async def test_dataset_pages(apify):
    def page(request):
        offset, size = int(request.url.params["offset"]), int(request.url.params["limit"])
        return httpx.Response(200, json=[{**ROW, "commentId": str(i)} for i in range(offset, min(2300, offset + size))])

    route = respx.get(f"{API}/datasets/d1/items").mock(side_effect=page)
    items, read = await apify.items("d1", 0)
    assert len(items) == read == 2300 and route.call_count == 3
    items, read = await apify.items("d1", 2290)
    assert [i.comment_id for i in items] == [str(i) for i in range(2290, 2300)] and read == 10


@respx.mock
async def test_failure_reason(apify):
    assert classify_message("Post is private or deleted") == "post_unavailable"
    real = "Scraped 0 comments from 1 post; not found: AAAAAAAAAAA; stop: the post was not found."
    assert classify_message(real) == "post_unavailable"
    assert classify_message("Comments are turned off") == "comments_disabled"
    respx.get(f"{API}/actor-runs/r1/log").respond(text="INFO this post has no comments")
    assert await apify.failure_reason(RemoteRun("r1", "d", "succeeded")) == "no_comments"
