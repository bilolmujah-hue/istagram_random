import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, update

from app.config import get_settings
from app.db import Session
from app.models import Comment, Run
from app.services.draws import forget_entries

log = logging.getLogger(__name__)


async def delete_old_comments() -> int:
    """7 kundan eski kommentlarni o'chiradi. Tanlovlar draws jadvalida qoladi."""
    border = datetime.now(UTC) - timedelta(days=get_settings().comments_ttl_days)
    async with Session() as session:
        ids = list(await session.scalars(
            select(Run.id).where(Run.finished_at < border, Run.comments_deleted_at.is_(None))
        ))
        if ids:
            await session.execute(delete(Comment).where(Comment.run_id.in_(ids)))
            await session.execute(update(Run).where(Run.id.in_(ids)).values(comments_deleted_at=datetime.now(UTC), preview=[]))
            await session.commit()
            forget_entries(ids)
    return len(ids)


async def cleanup_loop() -> None:
    while True:
        try:
            if count := await delete_old_comments():
                log.info("%s ta eski tahlil kommentlari o'chirildi", count)
        except Exception:
            log.exception("Tozalash xatosi")
        await asyncio.sleep(3600)
