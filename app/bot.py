import asyncio
import logging
import time
import uuid
from datetime import UTC, datetime, timedelta
from html import escape
from typing import Any

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import CommandStart
from aiogram.types import (
    BufferedInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MenuButtonWebApp,
    Message,
    WebAppInfo,
)
from sqlalchemy import select, update

from app.auth import upsert_user
from app.config import Settings
from app.db import Session
from app.errors import ERRORS, AppError
from app.links import parse_link
from app.models import ACTIVE, Analysis, Draw, Run
from app.services.analyses import submit
from app.services.avatars import AvatarService
from app.services.card import render_card
from app.services.pool import how, number, numbers, picked_from, short
from app.services.ratelimit import throttle

log = logging.getLogger(__name__)
WEBHOOK_PATH = "/telegram/webhook"


class Telegram:
    """Bot bilan bog'liq hamma narsa. Token bo'lmasa ilova ishlayveradi, xabar yuborilmaydi."""

    view_grace = 8.0  # ilova ochiq bo'lsa, natija shu vaqt ichida ko'riladi va xabar kerak bo'lmaydi

    def __init__(self, settings: Settings, avatars: AvatarService, bot: Bot | None = None) -> None:
        self.settings = settings
        self.avatars = avatars
        self.bot = bot or (
            Bot(settings.bot_token, default=DefaultBotProperties(parse_mode="HTML")) if settings.bot_token else None
        )
        self.jobs: Any = None
        self.dispatcher = Dispatcher()
        self.dispatcher.include_router(self._router())
        self._alerts: dict[str, float] = {}
        self.webhook_ok = False
        self.username: str | None = None

    def button(self, label: str, path: str = "") -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=label, web_app=WebAppInfo(url=self.settings.webapp_url + path))]
        ])

    async def setup(self) -> None:
        """Webhook, menyu tugmasi va tavsifni ilova o'zi sozlaydi."""
        if not self.bot:
            log.warning("BOT_TOKEN yo'q: bot o'chirilgan")
            return
        if not self.settings.webapp_url.startswith("https://"):
            log.warning("WEBAPP_URL https emas: webhook o'rnatilmadi")
            return
        for attempt in range(5):
            try:
                self.username = (await self.bot.get_me()).username
                await self.bot.set_webhook(
                    self.settings.webapp_url + WEBHOOK_PATH, secret_token=self.settings.webhook_secret,
                    allowed_updates=self.dispatcher.resolve_used_update_types(), max_connections=20,
                )
                await self.bot.set_chat_menu_button(
                    menu_button=MenuButtonWebApp(text="Ochish", web_app=WebAppInfo(url=self.settings.webapp_url))
                )
                await self.bot.set_my_commands([{"command": "start", "description": "Botni ochish"}])
                await self.bot.set_my_short_description("Instagram kommentlaridan adolatli g‘olib tanlaydi")
                self.webhook_ok = True
                log.info("Webhook o'rnatildi")
                return
            except TelegramAPIError as exc:
                log.error("Bot sozlanmadi (%s-urinish): %s", attempt + 1, type(exc).__name__)
                await asyncio.sleep(3 * (attempt + 1))

    async def close(self) -> None:
        if self.bot:
            await self.bot.session.close()

    def _router(self) -> Router:
        router = Router()

        @router.message(CommandStart(), F.chat.type == "private")
        async def start(message: Message) -> None:
            if not await self._user(message):
                return
            name = escape(message.from_user.first_name if message.from_user else "")
            await message.answer(
                f"Salom, {name}! 👋\n\nInstagram post yoki reel ostidagi kommentlardan g‘olibni adolatli tanlab beraman.\n\n"
                "Ilovani oching yoki post havolasini shu yerga yuboring.",
                reply_markup=self.button("🎲 Ochish"),
            )

        @router.message(F.chat.type == "private")
        async def any_message(message: Message) -> None:
            user = await self._user(message)
            if user:
                await self._link(message, user.id)

        return router

    async def _user(self, message: Message) -> Any:
        sender = message.from_user
        if not sender or sender.is_bot:
            return None
        try:
            async with Session() as session:
                return await upsert_user(session, sender.id, sender.username, sender.first_name)
        except AppError as exc:
            await message.answer(escape(exc.message))
            return None

    async def _link(self, message: Message, user_id: int) -> None:
        text = message.text or message.caption or ""
        # Matn ostiga yashirilgan havolalar ham tushunilsin
        for entity in message.entities or message.caption_entities or []:
            if entity.url:
                text += f"\n{entity.url}"
        try:
            throttle("bot", user_id, 10)
            link = parse_link(text)
            async with Session() as session:
                from app.models import User

                user = await session.get(User, user_id)
                analysis, created = await submit(session, user, link, source="bot")
        except AppError as exc:
            await message.answer(
                f"<b>{escape(exc.text.title)}</b>\n{escape(exc.message)}", reply_markup=self.button("🎲 Ochish")
            )
            return
        if created:
            self.jobs.spawn(analysis.run_id)
        path = f"/a/{analysis.id}"
        if analysis.run.status in ACTIVE:
            async with Session() as session:
                await session.execute(
                    update(Analysis).where(Analysis.id == analysis.id).values(source="bot", notified_at=None)
                )
                await session.commit()
            await message.answer(
                "Kommentlar yig‘ilmoqda. Odatda 1-5 daqiqa ketadi, tayyor bo‘lganda yozaman.",
                reply_markup=self.button("Jarayonni ko‘rish", path),
            )
        else:
            await message.answer(self._summary(analysis.run), reply_markup=self.button("🏆 Natijani ochish", path))

    @staticmethod
    def _summary(run: Run) -> str:
        likes = "noma’lum" if run.likes_count is None else number(run.likes_count)
        lines = [
            "<b>Kommentlar tayyor</b>", "", f"❤️ Layklar: {likes}",
        ]
        if run.comments_count is not None:
            lines.append(f"💬 Postda: {short(run.comments_count)} komment")
        lines += [
            f"👥 Tanlovda: {number(run.unique_authors)} kishi", "", f"Odamlar {how(run.method, run.days)}. Har kimga bitta imkoniyat.",
        ]
        return "\n".join(lines)

    async def _send(self, chat_id: int, text: str, markup: InlineKeyboardMarkup | None = None) -> None:
        if not self.bot:
            return
        for _ in range(3):
            try:
                await self.bot.send_message(chat_id, text, reply_markup=markup)
                return
            except TelegramRetryAfter as exc:
                await asyncio.sleep(exc.retry_after)
            except TelegramForbiddenError:
                return
            except TelegramAPIError as exc:
                log.warning("Xabar yuborilmadi: %s", type(exc).__name__)
                await asyncio.sleep(1)

    async def run_finished(self, run_id: uuid.UUID) -> None:
        async with Session() as session:
            run = await session.get(Run, run_id)
            rows = list(await session.scalars(
                select(Analysis).where(Analysis.run_id == run_id, Analysis.notified_at.is_(None))
            ))
        if run is None or run.status in ACTIVE:
            return
        for analysis in sorted(rows, key=lambda a: a.source != "bot"):
            if analysis.source != "bot":
                wait = self.view_grace - (datetime.now(UTC) - (run.finished_at or datetime.now(UTC))).total_seconds()
                await asyncio.sleep(max(0.0, wait))
            async with Session() as session:
                # Bir marta yuborish kafolati; ilovada ko'rib bo'lingan natija uchun xabar kerak emas
                query = update(Analysis).where(Analysis.id == analysis.id, Analysis.notified_at.is_(None))
                if analysis.source != "bot":
                    query = query.where(Analysis.viewed_at.is_(None))
                claimed = await session.scalar(query.values(notified_at=datetime.now(UTC)).returning(Analysis.id))
                await session.commit()
            if claimed is None:
                continue
            path = f"/a/{analysis.id}"
            if run.status == "done":
                await self._send(analysis.user_id, self._summary(run), self.button("🏆 Natijani ochish", path))
            else:
                text = ERRORS.get(run.error_code or "internal", ERRORS["internal"])
                await self._send(
                    analysis.user_id, f"<b>{escape(text.title)}</b>\n{escape(text.message)}",
                    self.button("🎲 Ochish"),
                )

    async def notify_missed(self) -> None:
        """Server o'chib yonganda yuborilmay qolgan xabarlar."""
        async with Session() as session:
            ids = set(await session.scalars(
                select(Run.id).join(Analysis, Analysis.run_id == Run.id).where(
                    Run.status.not_in(ACTIVE), Run.finished_at > datetime.now(UTC) - timedelta(hours=1),
                    Analysis.notified_at.is_(None), Analysis.viewed_at.is_(None),
                )
            ))
        for run_id in ids:
            await self.run_finished(run_id)

    async def alert_admins(self, code: str, detail: str) -> None:
        if time.monotonic() - self._alerts.get(code, -1e9) < 3600:
            return
        self._alerts[code] = time.monotonic()
        title = "Apify balansi tugadi" if code == "apify_balance" else "Apify sozlamasi noto‘g‘ri"
        for admin in self.settings.admins:
            await self._send(admin, f"⚠️ <b>{title}</b>\n<code>{escape(detail[:500])}</code>")

    async def send_card(self, user_id: int, draw: Draw) -> None:
        if not self.bot:
            raise AppError("bot_missing")
        url = draw.winners[0].get("avatar_url")
        photo = await self.avatars.fetch(url) if url else None
        public_url = f"{self.settings.webapp_url}/r/{draw.id}"
        png = await asyncio.to_thread(render_card, draw, public_url, photo[1] if photo else None)
        names = ", ".join(f"@{w['username']}" for w in draw.winners)
        label = {"random": "G‘olib", "zero_likes": "G‘olib", "top_likes": "Eng ko‘p layk yig‘gan"}[draw.mode]
        if len(draw.winners) > 1:
            label = "G‘oliblar"
        try:
            await self.bot.send_photo(
                user_id, BufferedInputFile(png, f"natija-{draw.id}.png"),
                caption=f"🏆 {label}: <b>{escape(names)}</b>\n"
                f"{picked_from(draw.mode, draw.participants)}, {how(draw.method, draw.days)}\n"
            f"{numbers(draw.comments_count, draw.people or draw.participants, draw.participants)}\n\nTekshirish: {public_url}",
            )
        except TelegramForbiddenError as exc:
            raise AppError("bot_blocked") from exc
        except TelegramAPIError as exc:
            log.warning("Karta yuborilmadi: %s", exc)
            raise AppError("bot_blocked" if "chat not found" in str(exc).lower() else "internal") from exc
