import json
from datetime import UTC, datetime

import httpx
import pytest
import respx

from app.providers.apify import API, ApifyProvider, classify_message, parse_item
from app.providers.base import ProviderError, RemoteRun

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
    assert item.post_likes == 1099990


@pytest.mark.parametrize("value", [None, "", -1])
def test_hidden_likes_is_none_not_zero(value):
    assert parse_item({**ROW, "postLikesCount": value}).post_likes is None


def test_parse_item_tolerates_gaps():
    assert parse_item({"error": "x"}) is None
    item = parse_item({"commentId": 1, "ownerUsername": "a", "timestamp": "buzuq"})
    assert item.text == "" and item.posted_at is None and item.likes == 0


@respx.mock
async def test_start(apify):
    route = respx.post(RUNS).respond(201, json={"data": {"id": "r1", "status": "READY", "defaultDatasetId": "d1"}})
    assert await apify.start(URL, 50) == RemoteRun("r1", "d1", "running")
    request = route.calls[0].request
    assert json.loads(request.content) == {"postUrls": URL, "maxCommentsPerPost": 50}
    assert request.headers["authorization"] == "Bearer SECRET-TOKEN" and "SECRET" not in str(request.url)
    assert "maxTotalChargeUsd" in str(request.url)


async def test_zero_limit_is_refused(apify):
    with pytest.raises(ValueError):
        await apify.start(URL, 0)


@respx.mock
@pytest.mark.parametrize("status,body,code,ambiguous", [
    (402, {"error": {"type": "not-enough-usage-to-run-paid-actor", "message": "x"}}, "apify_balance", False),
    (403, {"error": {"type": "x", "message": "Monthly usage hard limit exceeded"}}, "apify_balance", False),
    (401, {"error": {"type": "token-not-valid"}}, "apify_config", False),
    (502, {}, "network", True),
])
async def test_start_errors(apify, status, body, code, ambiguous):
    route = respx.post(RUNS).respond(status, json=body)
    with pytest.raises(ProviderError) as e:
        await apify.start(URL, 50)
    assert (e.value.code, e.value.ambiguous, route.call_count) == (code, ambiguous, 1)


@respx.mock
async def test_lost_response_is_ambiguous(apify):
    respx.post(RUNS).mock(side_effect=httpx.ReadTimeout("x"))
    with pytest.raises(ProviderError) as e:
        await apify.start(URL, 50)
    assert e.value.ambiguous


@respx.mock
async def test_find_started(apify):
    now = datetime.now(UTC)
    items = [{"id": f"r{i}", "status": "RUNNING", "defaultDatasetId": f"d{i}", "defaultKeyValueStoreId": f"k{i}",
              "startedAt": now.isoformat().replace("+00:00", "Z")} for i in (1, 2)]
    respx.get(RUNS).respond(json={"data": {"items": items}})
    respx.get(f"{API}/key-value-stores/k1/records/INPUT").respond(json={"postUrls": "boshqa"})
    respx.get(f"{API}/key-value-stores/k2/records/INPUT").respond(json={"postUrls": URL})
    assert (await apify.find_started(URL, now)).run_id == "r2"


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
    assert len([i async for i in apify.items("d1", 5000)]) == 2300 and route.call_count == 3
    assert len([i async for i in apify.items("d1", 50)]) == 50


@respx.mock
async def test_failure_reason(apify):
    assert classify_message("Post is private or deleted") == "post_unavailable"
    real = "Scraped 0 comments from 1 post; not found: AAAAAAAAAAA; stop: the post was not found."
    assert classify_message(real) == "post_unavailable"
    assert classify_message("Comments are turned off") == "comments_disabled"
    respx.get(f"{API}/actor-runs/r1/log").respond(text="INFO this post has no comments")
    assert await apify.failure_reason(RemoteRun("r1", "d", "succeeded")) == "no_comments"
