"""Komment yig'ish ishlari: boshlash, kuzatish, saqlash va qayta ishga tushganda davom ettirish."""

import asyncio
import logging
import random
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import delete, func, insert, or_, select, update

from app.config import Settings
from app.db import Session
from app.models import ACTIVE, Comment, Run
from app.providers.apify import classify_message
from app.providers.base import CommentItem, CommentProvider, ProviderError, Query
from app.services.collector import Collected, Collector

log = logging.getLogger(__name__)
ADMIN_ALERTS = {"apify_balance", "apify_config"}
PREVIEW = 80  # sahnadagi eng ko'p shar soni


class Notifier(Protocol):
    async def run_finished(self, run_id: uuid.UUID) -> None: ...
    async def alert_admins(self, code: str, detail: str) -> None: ...


class _AlreadyFinished(Exception):
    pass


class JobManager:
    def __init__(self, provider: CommentProvider, settings: Settings, notifier: Notifier,
                 backup: CommentProvider | None = None) -> None:
        self.provider = provider
        self.settings = settings
        self.notifier = notifier
        self.backup = backup
        self.worker = uuid.uuid4().hex
        self._tasks: dict[uuid.UUID, asyncio.Task[None]] = {}
        self._background: set[asyncio.Task[Any]] = set()
        self._slots = asyncio.Semaphore(3)
        self._remote = asyncio.Semaphore(5)  # bepul Apify tarifidagi parallel run'lar chegarasi
        self.lease_seconds = 24.0
        self.lease_poll = 2.0
        self.finish_seconds = 8.0  # to'xtatish va saqlashga: jami vaqt chegaradan oshmasin

    def spawn(self, run_id: uuid.UUID) -> None:
        if run_id in self._tasks:
            return
        task = asyncio.create_task(self._guard(run_id), name=f"run-{run_id}")
        self._tasks[run_id] = task
        task.add_done_callback(lambda _: self._tasks.pop(run_id, None))

    async def wait(self, run_id: uuid.UUID) -> None:
        if task := self._tasks.get(run_id):
            await asyncio.wait([task])

    async def resume(self) -> int:
        async with Session() as session:
            ids = list(await session.scalars(select(Run.id).where(Run.status.in_(ACTIVE))))
        for run_id in ids:
            self.spawn(run_id)
        return len(ids)

    async def shutdown(self) -> None:
        """Run'lar bazada faol qoladi va keyingi ishga tushishda davom etadi."""
        tasks = [*self._tasks.values(), *self._background]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        async with Session() as session:  # yangi jarayon kutib o'tirmasdan davom ettirsin
            await session.execute(update(Run).where(Run.worker == self.worker, Run.status.in_(ACTIVE)).values(worker=None))
            await session.commit()

    async def _guard(self, run_id: uuid.UUID) -> None:
        try:
            async with self._slots:
                await self._execute(run_id)
        except _AlreadyFinished:
            return
        except ProviderError as exc:
            log.warning("Run %s: %s", run_id, exc)
            await self._fail(run_id, exc.code, exc.detail)
        except Exception as exc:
            log.exception("Run %s kutilmagan xato", run_id)
            await self._fail(run_id, "internal", f"{type(exc).__name__}: {exc}"[:500])
        task = asyncio.create_task(self.notifier.run_finished(run_id))
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def _claim(self, run_id: uuid.UUID) -> Run:
        """Run'ni faqat bitta jarayon yuritadi; yurituvchi o'chib qolsa, boshqasi davom ettiradi."""
        while True:
            now = datetime.now(UTC)
            async with Session() as session:
                run = await session.scalar(
                    update(Run).where(
                        Run.id == run_id, Run.status.in_(ACTIVE),
                        or_(Run.worker.is_(None), Run.worker == self.worker,
                            Run.heartbeat_at < now - timedelta(seconds=self.lease_seconds)),
                    ).values(
                        worker=self.worker, heartbeat_at=now, status="collecting",
                        start_attempted_at=func.coalesce(Run.start_attempted_at, now),
                    ).returning(Run)
                )
                await session.commit()
                if run is not None:
                    return run
                other = await session.get(Run, run_id)
            if other is None or other.status not in ACTIVE:
                raise _AlreadyFinished
            await asyncio.sleep(self.lease_poll)

    async def _update(self, run_id: uuid.UUID, **values: Any) -> None:
        async with Session() as session:
            result = await session.execute(
                update(Run).where(Run.id == run_id, Run.status.in_(ACTIVE), Run.worker == self.worker)
                .values(heartbeat_at=datetime.now(UTC), **values).returning(Run.id)
            )
            if result.scalar() is None:
                raise _AlreadyFinished
            await session.commit()

    async def _heartbeat(self, run_id: uuid.UUID) -> None:
        while True:
            await asyncio.sleep(self.lease_seconds / 4)
            await self._update(run_id)

    async def _likes(self, run: Run, parts: list[dict[str, Any]], left: float) -> CommentItem | None:
        """Asosiy actor post laykini bermaydi: zaxira actor bitta komment bilan (~$0.001) aytadi."""
        if self.backup is None or left < 20:
            return None
        part = next((p for p in parts if p["lane"] == "likes"), None)
        try:
            async with asyncio.timeout(min(left - 10, 60)), self._remote:
                if part is None:
                    part = {"lane": "likes", "limit": 1}
                    parts.append(part)
                    remote = await self.backup.start(Query(run.url, 1), 60)
                    part.update(id=remote.run_id, dataset=remote.dataset_id)
                    await self._update(run.id, parts=list(parts))
                if not part.get("id"):
                    return None
                remote = await self.backup.get(part["id"])
                while remote.state == "running":
                    await asyncio.sleep(self.backup.poll_interval)
                    remote = await self.backup.get(part["id"])
                items, _ = await self.backup.items(part["dataset"], 0)
                return items[0] if items else None
        except (ProviderError, TimeoutError) as exc:
            log.info("Post layki olinmadi: %s", exc)  # ekranda "Noma'lum"
            return None

    def _collector(self, run: Run, provider: CommentProvider, budget: int, left: float, parts: list[dict[str, Any]]) -> Collector:
        preview: list[dict[str, Any]] = list(run.preview or [])

        async def on_people(count: int, fresh: list[CommentItem]) -> None:
            preview.extend({"username": i.username, "avatar_url": i.avatar_url} for i in fresh)
            del preview[:-PREVIEW]
            await self._update(run.id, collected=count, preview=list(preview))

        return Collector(
            provider, run.url, run.target_users, budget, left, self._remote, parts,
            lambda: self._update(run.id, parts=list(parts)), on_people,
        )

    async def _execute(self, run_id: uuid.UUID) -> None:
        run = await self._claim(run_id)
        beat = asyncio.create_task(self._heartbeat(run_id))
        parts: list[dict[str, Any]] = [dict(p) for p in run.parts]
        passed = (datetime.now(UTC) - (run.start_attempted_at or run.created_at)).total_seconds()
        left = max(0.0, self.settings.run_timeout_seconds - self.finish_seconds - passed)
        likes = asyncio.create_task(self._likes(run, parts, left))
        try:
            provider = self.provider
            collector = self._collector(run, provider, run.max_comments, left, parts)
            result = await collector.run()
            if not result.items and self.backup and self._broken(collector) and collector.left > 30:
                log.warning("Asosiy actor ishlamadi (%s), zaxiraga o'tildi", collector.error)
                provider = self.backup
                # Xuddi shu pulga: zaxira actor qimmatroq. Budjetdan asosiysida ketgani ayiriladi
                rate = self.provider.cost_per_1000 / provider.cost_per_1000
                budget = max(1, int((run.max_comments - result.paid) * rate))
                spent = result.paid
                collector = self._collector(run, provider, budget, collector.left, [])
                collector.simple = True
                result = await collector.run()
                extra = spent / 1000 * self.provider.cost_per_1000
            else:
                extra = 0.0
            if not result.items:
                raise await self._reason(collector, provider)
            await self._update(run_id, status="sorting")
            post = await likes
            cost = result.paid / 1000 * provider.cost_per_1000 + extra
            if self.backup and any(p["lane"] == "likes" and p.get("id") for p in parts):
                cost += 0.001 + self.backup.cost_per_1000 / 1000
            await self._save(run_id, result, post, round(cost, 5))
        finally:
            for task in (beat, likes):
                task.cancel()
            await asyncio.gather(beat, likes, return_exceptions=True)

    @staticmethod
    def _broken(collector: Collector) -> bool:
        """Post emas, actorning o'zi aybdormi?"""
        if collector.error:
            return collector.error.code in ("apify_config", "internal", "network")
        return collector.last is not None and collector.last.state == "failed" and not classify_message(collector.last.message)

    @staticmethod
    async def _reason(collector: Collector, provider: CommentProvider) -> ProviderError:
        if collector.error:
            code = "network" if collector.error.code == "busy" else collector.error.code
            return ProviderError(code, collector.error.detail)
        last = collector.last
        if last is None or last.state == "timed_out" or collector.left <= 1:
            return ProviderError("timeout", last.message if last else "")
        return ProviderError(await provider.failure_reason(last), last.message or f"holat: {last.state}")

    async def _save(self, run_id: uuid.UUID, result: Collected, post: CommentItem | None, cost: float) -> None:
        rows = [
            {
                "run_id": run_id, "comment_id": i.comment_id, "username": i.username, "owner_id": i.owner_id,
                "text": i.text, "likes": min(i.likes, 2_147_483_647), "posted_at": i.posted_at,
                "avatar_url": i.avatar_url, "is_verified": i.is_verified,
            }
            for i in result.items
        ]
        people = {r["owner_id"] or r["username"]: r for r in rows}
        sources = [*result.items, *([post] if post else [])]
        async with Session() as session:
            # Deploy paytida ikki jarayon bir run'ni tugatsa, faqat bittasi saqlaydi
            run = await session.get(Run, run_id, with_for_update=True)
            if run is None or run.status not in ACTIVE or run.worker != self.worker:
                raise _AlreadyFinished
            await session.execute(delete(Comment).where(Comment.run_id == run_id))
            for start in range(0, len(rows), 1000):
                await session.execute(insert(Comment), rows[start : start + 1000])
            run.status = "done"
            run.finished_at = datetime.now(UTC)
            run.loaded_count = len(rows)
            run.unique_authors = run.collected = len(people)
            run.zero_like_count = len({r["owner_id"] or r["username"] for r in rows if r["likes"] == 0})
            run.likes_count = next((i.post_likes for i in sources if i.post_likes is not None), None)
            run.comments_count = max((i.post_comments for i in sources if i.post_comments is not None), default=None)
            run.owner_username = run.owner_username or next((i.post_owner for i in result.items if i.post_owner), None)
            run.is_partial = result.stop != "target"
            run.paid_count, run.method, run.days, run.stop_reason = result.paid, result.method, result.days, result.stop
            run.preview = [
                {"username": r["username"], "avatar_url": r["avatar_url"]}
                for r in random.sample(list(people.values()), min(PREVIEW, len(people)))
            ]
            run.cost_usd = cost
            await session.commit()

    async def _fail(self, run_id: uuid.UUID, code: str, detail: str) -> None:
        async with Session() as session:
            await session.execute(
                update(Run).where(Run.id == run_id, Run.status.in_(ACTIVE), Run.worker == self.worker).values(
                    status="failed", error_code=code, error_detail=detail[:1000], finished_at=datetime.now(UTC),
                )
            )
            await session.commit()
        if code in ADMIN_ALERTS:
            await self.notifier.alert_admins(code, detail)
