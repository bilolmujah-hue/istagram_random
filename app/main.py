import asyncio
import hmac
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from html import escape
from pathlib import Path
from typing import Any

from aiogram.types import Update
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from sqlalchemy import text

from app.bot import WEBHOOK_PATH, Telegram
from app.config import Settings, get_settings
from app.db import Session, engine
from app.errors import AppError, error_payload
from app.models import Draw
from app.providers.apify import ApifyProvider
from app.providers.base import CommentProvider
from app.providers.mock import MockProvider
from app.routers import admin, api
from app.services.avatars import AvatarService
from app.services.cleanup import cleanup_loop
from app.services.jobs import JobManager

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
# httpx so'rov manzillarini, aiogram esa token bor URL'ni logga yozmasin
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("app")
DIST = Path(__file__).resolve().parent.parent / "web" / "dist"

CSP = (
    "default-src 'self'; script-src 'self' https://telegram.org; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self' data: blob:; worker-src 'self' blob:; "
    "object-src 'none'; base-uri 'none'; form-action 'self'; "
    "frame-ancestors 'self' https://web.telegram.org https://*.telegram.org"
)


def make_provider(settings: Settings) -> CommentProvider:
    if settings.provider == "mock":
        return MockProvider(settings.mock_delay)
    return ApifyProvider(
        settings.apify_token, settings.apify_actor, settings.apify_cost_per_1000
    )


def make_backup(settings: Settings) -> CommentProvider | None:
    if settings.provider == "mock" or not settings.apify_backup_actor:
        return None
    return ApifyProvider(settings.apify_token, settings.apify_backup_actor, settings.apify_backup_cost_per_1000)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    settings.check()
    avatars = AvatarService()
    telegram = Telegram(settings, avatars)
    provider = make_provider(settings)
    backup = make_backup(settings)
    jobs = JobManager(provider, settings, telegram, backup)
    telegram.jobs = jobs
    app.state.avatars, app.state.telegram, app.state.jobs = avatars, telegram, jobs
    app.state.updates = set()
    resumed = await jobs.resume()
    log.info("Ishga tushdi: provider=%s, davom ettirilgan ishlar=%s", settings.provider, resumed)
    background = [asyncio.create_task(c) for c in (telegram.setup(), telegram.notify_missed(), cleanup_loop())]
    yield
    for task in background:
        task.cancel()
    await asyncio.gather(*background, *app.state.updates, return_exceptions=True)
    await jobs.shutdown()
    await provider.close()
    if backup:
        await backup.close()
    await avatars.close()
    await telegram.close()
    await engine.dispose()


app = FastAPI(title="Instagram Random", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(api.router)
app.include_router(admin.router)


@app.middleware("http")
async def security_headers(request: Request, call_next: Any) -> Response:
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/") and "cache-control" not in response.headers:
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(AppError)
async def app_error(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(exc.payload(), status_code=exc.text.status)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    if any("path" in e["loc"] for e in exc.errors()):
        return JSONResponse(error_payload("not_found"), status_code=404)
    return JSONResponse(error_payload("bad_request"), status_code=422)


@app.exception_handler(Exception)
async def unknown_error(_: Request, exc: Exception) -> JSONResponse:
    log.error("Kutilmagan xato: %s", type(exc).__name__)
    return JSONResponse(error_payload("internal"), status_code=500)


@app.get("/health")
async def health(request: Request) -> JSONResponse:
    try:
        async with asyncio.timeout(5), Session() as session:
            await session.execute(text("SELECT 1"))
    except Exception:
        log.exception("Baza javob bermadi")
        return JSONResponse({"status": "error", "database": False}, status_code=503)
    telegram: Telegram = request.app.state.telegram
    return JSONResponse({
        "status": "ok", "database": True, "bot": telegram.bot is not None, "webhook": telegram.webhook_ok,
    })


@app.post(WEBHOOK_PATH)
async def webhook(request: Request) -> Response:
    secret = get_settings().webhook_secret
    given = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    telegram: Telegram = request.app.state.telegram
    if not secret or not telegram.bot or not hmac.compare_digest(secret.encode(), given.encode()):
        return Response(status_code=403)
    try:
        update = Update.model_validate(await request.json(), context={"bot": telegram.bot})
    except (ValidationError, ValueError):
        return Response(status_code=200)
    # Darrov 200: aks holda Telegram xabarni qayta yuboradi
    task = asyncio.create_task(telegram.dispatcher.feed_update(telegram.bot, update))
    request.app.state.updates.add(task)
    task.add_done_callback(request.app.state.updates.discard)
    task.add_done_callback(_log_failure)
    return Response(status_code=200)


def _log_failure(task: asyncio.Task[Any]) -> None:
    if not task.cancelled() and task.exception():
        log.error("Bot handler xatosi", exc_info=task.exception())


if (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
async def spa(path: str) -> Response:
    if path.startswith("api/"):
        return JSONResponse(error_payload("not_found"), status_code=404)
    file = (DIST / path).resolve()
    if path and file.is_relative_to(DIST) and file.is_file():
        return FileResponse(file)
    index = DIST / "index.html"
    if not index.is_file():
        return HTMLResponse("Frontend build qilinmagan", status_code=503)
    html = index.read_text(encoding="utf-8")
    if path.startswith("r/"):
        async with Session() as session:
            draw = await session.get(Draw, path[2:].strip("/")[:64])
        if draw:
            names = escape(", ".join("@" + w["username"] for w in draw.winners))
            title = f"Tanlov natijasi: {names}"
            html = html.replace("<title>Instagram Random</title>",
                                f'<title>{title}</title><meta property="og:title" content="{title}">'
                                '<meta property="og:description" content="Natija o‘zgartirilmagan, serverda saqlangan.">')
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})
