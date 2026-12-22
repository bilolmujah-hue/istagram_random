"""Bitta postdan iloji boricha ko'p HAR XIL odamni, belgilangan pul va vaqt ichida yig'adi.

Instagram kommentlarni faqat yangisidan eskisiga beradi, actor esa har so'rovda boshidan o'qiydi: o'qish bepul,
faqat berilgan komment pullik. Shuning uchun:
  1. Qisqa "newest" so'rovlar ko'p yozadiganlarni topadi, keyingi so'rovlar ularni excludeUsernames bilan bepul o'tkazadi.
  2. Katta postda bir necha vaqt bo'lagi parallel o'qiladi va har biri oldingi so'rov to'xtagan joydan davom etadi.
     Har xil odam yozgan postda bo'laklar butun davrga teng tarqaladi. Bir necha kishi yozib tashlagan postda esa
     yaqin vaqtga zichroq: parallel run'lar bir-birini sekinlashtiradi (jami ~150 komment/s), 12 000 komment
     chuqurlikka yetish yolg'iz run'da ham ~105 soniya, shuning uchun uchta chuqur so'rov hamma vaqtni yeb qo'yadi.
  3. Kichik postda hamma ochiq komment bitta so'rovda olinadi.
"""

import asyncio
import logging
import math
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any

from app.providers.base import CommentItem, CommentProvider, ProviderError, Query, RemoteRun

log = logging.getLogger(__name__)
FIRST, SMALL, BIG = 60, 40, 200  # bitta so'rovdagi kommentlar
LANES = 3
# Post davrining bo'laklari (0 - hozir, 1 - post chiqqan payt), ochilish tartibida: o'rtasi, yangisi, eskisi...
SLICES = ((1 / 4, 3 / 8), (1 / 16, 1 / 8), (1 / 2, 3 / 4), (1 / 8, 1 / 4), (3 / 8, 1 / 2), (3 / 4, 1))
NEWEST_SHARE = 0.4
# Ko'p yozilgan post: (davr ulushi, birinchi so'rov chegarasi). 35 kunlik postda ~3 soat, 13 soat, 2 kun oldin
CROWDED = ((1 / 256, 60), (1 / 64, 100), (1 / 16, 250))
WARM_SECONDS, WARM_ROUNDS = 20, 3
DIVERSE = 0.5  # bitta pullik kommentga shuncha yangi odam chiqsa, post har xil odamli
MARGIN = 8.0  # bundan kam vaqt qolsa yangi so'rov ochilmaydi
STALE = 24  # ketma-ket shuncha pullik komment yangi odam bermasa, so'rov to'xtatiladi


@dataclass
class Lane:
    key: str
    limit: int
    newer: datetime | None = None
    older: datetime | None = None
    start: float = 0.0  # davrning qaysi ulushidan boshlanadi: katta bo'lsa chuqurroq o'qiladi
    quota: int = 0  # shuncha odamdan keyin boshqa bo'laklarga navbat beradi
    rounds: int = 0
    people: int = 0
    gain: float = 1.0  # oxirgi so'rovda bitta pullik kommentga to'g'ri kelgan yangi odam
    took: float = 0.0
    pace: float = 0.0  # oxirgi so'rovda soniyasiga yangi odam
    empty: int = 0  # ketma-ket "boshqa komment yo'q" javoblari
    active: bool = False
    done: bool = False


@dataclass
class Collected:
    items: list[CommentItem] = field(default_factory=list)
    people: int = 0
    paid: int = 0
    method: str = "newest"
    days: int = 0
    stop: str = "exhausted"  # target | budget | time | exhausted


class Collector:
    def __init__(
        self, provider: CommentProvider, url: str, target: int, budget: int, seconds: float,
        slots: asyncio.Semaphore | None = None, parts: list[dict[str, Any]] | None = None,
        on_parts: Callable[[], Awaitable[None]] | None = None,
        on_people: Callable[[int, list[CommentItem]], Awaitable[None]] | None = None,
    ) -> None:
        self.provider, self.url, self.target, self.budget = provider, url, target, budget
        self.started = time.monotonic()
        self.deadline = self.started + seconds
        self.slots = slots or asyncio.Semaphore(LANES)
        self.parts = parts if parts is not None else []
        self.on_parts, self.on_people = on_parts, on_people
        self.items: dict[str, CommentItem] = {}
        self.names: dict[str, str | None] = {}  # username -> ownerId
        self.people: dict[str, CommentItem] = {}
        self.paid = self.reserved = 0
        self.total: int | None = None
        self.newest = Lane("newest", FIRST)
        self.lanes = [self.newest]
        self.full = False
        self.swept = False
        self.simple = False  # filtrlarni bilmaydigan zaxira actor: bitta so'rov, eng yangilari
        self.halt = self.exhausted = False
        self._fresh: list[CommentItem] = []
        self.last: RemoteRun | None = None
        self.error: ProviderError | None = None

    @property
    def left(self) -> float:
        return self.deadline - time.monotonic()

    # --- odamlar hisobi ---

    def _take(self, items: list[CommentItem], lane: Lane) -> int:
        fresh = []
        for item in items:
            if item.comment_id in self.items:
                continue
            self.items[item.comment_id] = item
            if item.post_comments is not None:
                self.total = max(self.total or 0, item.post_comments)
            known = item.username in self.names or (item.owner_id is not None and item.owner_id in self.people)
            if item.owner_id or item.username not in self.names:
                self.names[item.username] = item.owner_id
            if not known:
                self.people[item.owner_id or item.username] = item
                fresh.append(item)
        lane.people += len(fresh)
        self._fresh += fresh
        return len(fresh)

    async def _report(self) -> None:
        if self.on_people:
            fresh, self._fresh = self._fresh, []
            await self.on_people(len(self.people), fresh)

    # --- qaysi yo'lakni ochish ---

    def _plan(self) -> bool:
        """Birinchi so'rovdan keyin post kattaligi ma'lum bo'ladi. False: reja tuzishga hali erta."""
        room = self.budget - self.paid
        if self.simple:
            self.newest.done = True
            return True
        if self.total is not None and self.total <= room:
            self.full = True
            self.newest.limit = max(1, room)
            self.newest.older = None  # hammasi boshidan, hech kim chiqarilmasdan olinadi
            return True
        # Avval ko'p yozadiganlarni topamiz: chuqur so'rovlar uzoq, ularni keyin tuzatib bo'lmaydi
        warm = time.monotonic() - self.started > WARM_SECONDS
        gain = len(self.people) / max(1, self.paid)  # bitta pullik kommentga nechta yangi odam
        if not warm and self.newest.rounds < WARM_ROUNDS and gain < DIVERSE:
            return False
        born = self.provider.born(self.url)
        now = datetime.now(UTC)
        if not born or now - born < timedelta(hours=6):
            return True
        if gain < DIVERSE:
            starts = [now - (now - born) * start for start, _ in CROWDED]
            self.newest.newer = starts[0]
            for i, (start, limit) in enumerate(CROWDED):
                newer = starts[i + 1] if i + 1 < len(starts) else None
                self.lanes.append(Lane(f"{start:g}", limit, newer, starts[i], start))
            return True
        self.newest.quota = math.ceil(self.target * NEWEST_SHARE)
        quota = math.ceil(self.target * (1 - NEWEST_SHARE) / len(SLICES))
        limit = max(SMALL, math.ceil(quota * min(2.5, 1.1 / gain)))
        for start, end in SLICES:
            newer = now - (now - born) * end if end < 1 else None
            self.lanes.append(Lane(f"{start:g}", limit, newer, now - (now - born) * start, start, quota))
        return True

    def _expected(self, lane: Lane) -> float:
        """Bo'lakkacha o'qib borish vaqti: yangiroq bo'laklarda ko'rilganidan kam bo'lmaydi."""
        return max(other.took for other in self.lanes if other.start <= lane.start)

    def _next(self) -> Lane | None:
        if self.halt or self.left < MARGIN or self.budget - self.paid - self.reserved < 1:
            return None
        ready = [
            lane for lane in self.lanes
            if not lane.active and not lane.done and self._expected(lane) * 1.15 < self.left - MARGIN / 2
        ]
        # Ulushini olgan bo'lak qolganlarini kutadi: tanlov faqat eng yangilaridan iborat bo'lib qolmasin
        waiting = any(not lane.done and lane.people < lane.quota for lane in self.lanes if lane.active or lane in ready)
        if waiting and self.left > 60:
            ready = [lane for lane in ready if lane.people < lane.quota]
        # Avval ochilmaganlari, keyin soniyasiga eng ko'p yangi odam beradigani
        return min(ready, key=lambda lane: (lane.rounds > 0, -lane.pace, lane.start if self.newest.quota == 0 else 0), default=None)

    # --- bitta pullik so'rov ---

    async def _start(self, query: Query, part: dict[str, Any]) -> RemoteRun | None:
        while True:
            try:
                return await self.provider.start(query, int(self.left))
            except ProviderError as exc:
                if exc.ambiguous:
                    part["lost"] = True  # pul ketgan bo'lishi mumkin: budjetdan yechilgan bo'lib qoladi
                    self.error = exc
                    log.warning("Start javobi yo'qoldi: %s", exc.detail)
                    return None
                part["void"] = True
                if exc.code not in ("busy", "network") or self.left < 15 or self.halt:
                    raise
                await asyncio.sleep(min(3.0, self.provider.poll_interval * 2))
                part.pop("void")

    async def _round(self, lane: Lane, part: dict[str, Any] | None = None) -> None:
        begun = time.monotonic()
        room = self.budget - self.paid - self.reserved
        limit = part["limit"] if part else min(lane.limit, room)
        self.reserved += limit
        read = people = stale = 0
        remote: RemoteRun | None = None
        try:
            async with self.slots:
                if part is None and (self.halt or self.left < MARGIN):
                    return
                if part is None:
                    part = {"lane": lane.key, "limit": limit}
                    self.parts.append(part)
                    # Hammasi sig'sa hech kim chiqarilmaydi: eng ko'p layk olgan komment ham to'g'ri topiladi
                    known = () if self.full and not self.swept else tuple(self.names)
                    self.swept = self.full
                    query = Query(self.url, limit, lane.newer, lane.older, known)
                    await self._save_parts()
                    remote = await self._start(query, part)
                    if remote is None:
                        read = limit
                        return
                    part.update(id=remote.run_id, dataset=remote.dataset_id)
                    await self._save_parts()
                else:
                    remote = await self.provider.get(part["id"])
                while True:
                    running = remote.state == "running"
                    if running and (self.halt or self.left <= 0 or (stale >= self._patience(begun) and self._repeatable(lane, begun))):
                        await self.provider.abort(remote.run_id)
                        await asyncio.sleep(min(1.5, self.provider.poll_interval))
                        running = False
                        aborted = True
                    else:
                        aborted = False
                    if part.get("dataset"):
                        items, count = await self.provider.items(part["dataset"], read)
                        read += count
                        got = self._take(items, lane)
                        times = [i.posted_at for i in items if i.posted_at]
                        if times and not self.full:  # keyingi so'rov shu yerdan davom etadi
                            lane.older = min(times) if lane.older is None else min(lane.older, *times)
                        people += got
                        stale = 0 if got else stale + count
                        await self._report()
                    if len(self.people) >= self.target:
                        self.halt = True
                    if not running:
                        break
                    await asyncio.sleep(self.provider.poll_interval)
                    remote = await self.provider.get(remote.run_id)
                self.last = remote
                self._judge(lane, remote, limit, read, people, aborted, time.monotonic() - begun)
        except ProviderError as exc:
            self.error = exc
            lane.done = True
            log.warning("Yo'lak %s: %s", lane.key, exc)
            if remote:  # nazoratsiz qolgan run pul sarflamasin
                await self.provider.abort(remote.run_id)
                read = max(read, limit)
        finally:
            lane.took = max(lane.took, time.monotonic() - begun)
            lane.rounds += 1
            lane.active = False
            self.reserved -= limit
            self.paid += min(read, limit)

    @staticmethod
    def _patience(begun: float) -> float:
        """Chuqurga yetib borish uzoq bo'lsa, qaytadan boshlagandan ko'ra biroz ortiqcha to'lash foydali."""
        return STALE + (time.monotonic() - begun)

    def _repeatable(self, lane: Lane, begun: float) -> bool:
        return not self.full and (time.monotonic() - begun) * 1.3 < self.left - 10

    def _judge(
        self, lane: Lane, remote: RemoteRun, limit: int, read: int, people: int, aborted: bool, took: float
    ) -> None:
        lane.gain = people / read if read else 0.0
        lane.pace = people / max(took, 0.01)
        if aborted or read >= limit:
            lane.empty = 0
            if not self.full and (lane is self.newest or not lane.quota):
                base = SMALL if took < 20 else 100 if took < 60 else 250
                lane.limit = max(base, min(BIG, lane.limit * 2)) if lane.gain >= 0.4 else base
            return
        if remote.state != "succeeded":
            lane.done = not read
            return
        # Oxirigacha o'qildi. Instagram ba'zan ro'yxatni erta uzadi: katta postda tez kelgan javobga ishonmaymiz
        lane.empty += 1
        whole = self.total is not None and len(self.items) >= self.total * 0.8
        if lane is not self.newest and not read and took > 20:
            for other in self.lanes:  # ro'yxat shu yergacha yetmaydi, eskiroqlariga ham yetmaydi
                other.done |= other.start >= lane.start
        if whole or lane.empty >= (4 if (self.total or 0) > 2000 and took < 10 else 2):
            lane.done = True
            if whole or all(other.done for other in self.lanes):
                self.exhausted = self.halt = True

    async def _save_parts(self) -> None:
        if self.on_parts:
            await self.on_parts()

    # --- asosiy sikl ---

    async def run(self) -> Collected:
        active: set[asyncio.Task[None]] = set()
        if self.simple:
            self.newest.limit = self.budget
        # Oldingi jarayon ochgan so'rovlar: to'langan ma'lumot yo'qolmaydi
        for part in list(self.parts):
            if part["lane"] == "likes" or part.get("void"):
                continue
            if part.get("id"):
                active.add(asyncio.create_task(self._round(Lane(part["lane"], part["limit"]), part)))
            else:
                self.paid += part["limit"]
        planned = False
        try:
            if active:
                await asyncio.gather(*active)
                active.clear()
                self.error = None
            while True:
                if self.items and not planned:
                    planned = self._plan()
                while len(active) < LANES and (lane := self._next()):
                    lane.active = True
                    active.add(asyncio.create_task(self._round(lane)))
                if not active:
                    break
                finished, active = await asyncio.wait(active, return_when=asyncio.FIRST_COMPLETED)
                for task in finished:
                    task.result()
        finally:
            for task in active:
                task.cancel()
            await asyncio.gather(*active, return_exceptions=True)
        return self._result()

    def _result(self) -> Collected:
        # Bir manba ID'siz bersa ham, o'sha username bitta odam bo'lib qoladi
        items = [
            i if i.owner_id or not self.names.get(i.username) else replace(i, owner_id=self.names[i.username])
            for i in self.items.values()
        ]
        tashkent = timedelta(hours=5)
        days = len({(i.posted_at + tashkent).date() for i in items if i.posted_at})
        keys = {part["lane"] for part in self.parts if part.get("id")}
        method = "days" if days >= 3 else "all" if self.full else "mixed" if keys - {"newest", "likes"} else "newest"
        stop = (
            "target" if len(self.people) >= self.target
            else "exhausted" if self.exhausted
            else "budget" if self.budget - self.paid < 1
            else "time"
        )
        return Collected(items, len(self.people), self.paid, method, days, stop)

