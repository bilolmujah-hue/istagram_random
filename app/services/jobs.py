"""Komment yig'ish ishlari: boshlash, kuzatish, saqlash va qayta ishga tushganda davom ettirish."""

import asyncio
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import delete, insert, select, update

from app.config import Settings
from app.db import Session
from app.models import ACTIVE, Comment, Run
from app.providers.base import CommentItem, CommentProvider, ProviderError, RemoteRun
from app.services.pool import is_newest_first

log = logging.getLogger(__name__)
ADMIN_ALERTS = {"apify_balance", "apify_config"}


class Notifier(Protocol):
    async def run_finished(self, run_id: uuid.UUID) -> None: ...
    async def alert_admins(self, code: str, detail: str) -> None: ...


class _AlreadyFinished(Exception):
    pass


class JobManager:
    def __init__(self, provider: CommentProvider, settings: Settings, notifier: Notifier) -> None:
        self.provider = provider
        self.settings = settings
        self.notifier = notifier
        self._tasks: dict[uuid.UUID, asyncio.Task[None]] = {}
        self._background: set[asyncio.Task[Any]] = set()
        self._slots = asyncio.Semaphore(6)
        self.start_retry_delay = 2.0
        self.lookup_delay = 5.0
        self.start_grace = 45.0  # boshqa jarayonning start so'rovi (HTTP timeout 30s) tugashini kutish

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

    async def _load(self, run_id: uuid.UUID) -> Run:
        async with Session() as session:
            run = await session.get(Run, run_id)
        if run is None or run.status not in ACTIVE:
            raise _AlreadyFinished
        return run

    async def _update(self, run_id: uuid.UUID, **values: Any) -> None:
        async with Session() as session:
            result = await session.execute(
                update(Run).where(Run.id == run_id, Run.status.in_(ACTIVE)).values(**values).returning(Run.id)
            )
            if result.scalar() is None:
                raise _AlreadyFinished
            await session.commit()

    async def _start(self, run: Run) -> RemoteRun:
        """Pullik run'ni aynan bir marta boshlaydi."""
        now = datetime.now(UTC)
        async with Session() as session:
            claimed = await session.scalar(
                update(Run).where(Run.id == run.id, Run.start_attempted_at.is_(None))
                .values(start_attempted_at=now).returning(Run.id)
            )
            await session.commit()
        if claimed is None:
            # Oldingi jarayon boshlagan, lekin ID saqlanmagan bo'lishi mumkin
            while True:
                run = await self._load(run.id)
                if run.external_run_id:
                    return await self.provider.get(run.external_run_id)
                if datetime.now(UTC) - (run.start_attempted_at or now) > timedelta(seconds=self.start_grace):
                    break
                await asyncio.sleep(min(1.0, self.lookup_delay))
            found = await self.provider.find_started(run.url, run.start_attempted_at or now)
            if found is None:
                raise ProviderError("network", "start natijasi noma'lum, ikkinchi pullik run ochilmadi")
            return found
        for attempt in range(3):
            try:
                return await self.provider.start(run.url, run.max_comments)
            except ProviderError as exc:
                if exc.ambiguous:
                    await asyncio.sleep(self.lookup_delay)
                    found = await self.provider.find_started(run.url, now)
                    if found is None:
                        raise
                    return found
                if exc.code != "network" or attempt == 2:
                    raise
                await asyncio.sleep(self.start_retry_delay * (attempt + 1))
        raise AssertionError("unreachable")

    async def _execute(self, run_id: uuid.UUID) -> None:
        run = await self._load(run_id)
        if run.external_run_id:
            remote = await self.provider.get(run.external_run_id)
        else:
            remote = await self._start(run)
            await self._update(
                run_id, external_run_id=remote.run_id, dataset_id=remote.dataset_id, status="collecting"
            )
            run = await self._load(run_id)
        deadline = (run.start_attempted_at or run.created_at) + timedelta(
            seconds=self.settings.run_timeout_seconds
        )
        dataset = remote.dataset_id or run.dataset_id
        while remote.state == "running":
            if datetime.now(UTC) >= deadline:
                await self.provider.abort(remote.run_id)
                await asyncio.sleep(min(2.0, self.provider.poll_interval))
                remote = RemoteRun(remote.run_id, dataset, "timed_out")
                break
            await asyncio.sleep(self.provider.poll_interval)
            remote = await self.provider.get(remote.run_id)
            if dataset and remote.state == "running":
                try:
                    collected = await self.provider.count(dataset)
                except ProviderError:
                    continue  # son faqat ko'rsatish uchun
                await self._update(run_id, collected=collected)

        await self._update(run_id, status="sorting")
        items = await self._read(dataset, run.max_comments)
        if not items and remote.state == "succeeded":
            await asyncio.sleep(self.provider.poll_interval)  # dataset kechikib ko'rinishi mumkin
            items = await self._read(dataset, run.max_comments)
        if not items:
            code = "timeout" if remote.state == "timed_out" else await self.provider.failure_reason(remote)
            raise ProviderError(code, remote.message or f"holat: {remote.state}")
        # To'langan ma'lumot yo'qolmaydi: chala bo'lsa, buni foydalanuvchiga aytamiz
        await self._save(run_id, items, partial=remote.state != "succeeded")

    async def _read(self, dataset: str | None, limit: int) -> dict[str, CommentItem]:
        if not dataset:
            return {}
        return {item.comment_id: item async for item in self.provider.items(dataset, limit)}

    def _cost(self, count: int) -> float:
        return round(count / 1000 * self.settings.apify_cost_per_1000 + self.settings.apify_cost_per_run, 5)

    async def _save(self, run_id: uuid.UUID, items: dict[str, CommentItem], partial: bool) -> None:
        rows = [
            {
                "run_id": run_id, "comment_id": i.comment_id, "username": i.username, "text": i.text,
                "likes": min(i.likes, 2_147_483_647), "posted_at": i.posted_at, "avatar_url": i.avatar_url,
                "is_verified": i.is_verified,
            }
            for i in items.values()
        ]
        async with Session() as session:
            # Deploy paytida ikki jarayon bir run'ni tugatsa, faqat bittasi saqlaydi
            run = await session.get(Run, run_id, with_for_update=True)
            if run is None or run.status not in ACTIVE:
                raise _AlreadyFinished
            await session.execute(delete(Comment).where(Comment.run_id == run_id))
            for start in range(0, len(rows), 1000):
                await session.execute(insert(Comment), rows[start : start + 1000])
            run.status = "done"
            run.finished_at = datetime.now(UTC)
            run.loaded_count = run.collected = len(rows)
            run.unique_authors = len({r["username"] for r in rows})
            run.zero_like_count = sum(r["likes"] == 0 for r in rows)
            run.likes_count = next((i.post_likes for i in items.values() if i.post_likes is not None), None)
            run.comments_count = max(
                (i.post_comments for i in items.values() if i.post_comments is not None), default=None
            )
            run.is_partial = partial
            some_left = partial or (len(rows) >= run.max_comments and (run.comments_count or 0) > len(rows))
            run.is_newest = some_left and is_newest_first([r["posted_at"] for r in rows])
            run.cost_usd = self._cost(len(rows))
            await session.commit()

    async def _fail(self, run_id: uuid.UUID, code: str, detail: str) -> None:
        async with Session() as session:
            await session.execute(
                update(Run).where(Run.id == run_id, Run.status.in_(ACTIVE)).values(
                    status="failed", error_code=code, error_detail=detail[:1000], finished_at=datetime.now(UTC),
                    cost_usd=0,
                )
            )
            await session.commit()
        if code in ADMIN_ALERTS:
            await self.notifier.alert_admins(code, detail)
