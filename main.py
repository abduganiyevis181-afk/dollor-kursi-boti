"""Unified entrypoint for UZCURRENCY: FastAPI backend + APScheduler + Telegram Bot."""
from __future__ import annotations

import asyncio
import logging

import uvicorn
from aiogram import Bot, Dispatcher
from aiogram.types import MenuButtonWebApp, WebAppInfo

from backend.app import create_app
from bot.runner import create_bot_and_dispatcher
from config import get_settings
from database.session import SessionLocal, init_db
from services.alert_service import evaluate_and_dispatch_alerts
from services.currency_service import sync_all_rates
from services.scheduler import CurrencyScheduler
from services.tunnel_service import is_ephemeral_or_empty_url, start_auto_tunnel

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
# Prevent httpx/aiogram from leaking token URLs in INFO logs
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("uzcurrency.main")


async def run_bot_polling(bot: Bot, dp: Dispatcher) -> None:
    """Keep a Telegram polling failure from taking down the HTTP API."""
    try:
        await dp.start_polling(bot, handle_signals=False)
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception(
            "Telegram polling stopped unexpectedly. Check BOT_TOKEN and make sure "
            "no other service is polling with the same token; the HTTP API stays up."
        )


async def run_platform() -> None:
    settings = get_settings()
    init_db()

    bot, dp = create_bot_and_dispatcher()

    # Initial sync before serving requests
    db = SessionLocal()
    try:
        sync_summary = await sync_all_rates(db)
        logger.info("Initial rate sync: %s", sync_summary)
        await evaluate_and_dispatch_alerts(db, bot=bot)
    finally:
        db.close()

    scheduler = CurrencyScheduler(bot=bot)
    scheduler.start()

    app = create_app(bot=bot, enable_lifespan_sync=False)
    config = uvicorn.Config(
        app,
        host=settings.api_host,
        port=settings.api_port,
        log_level="info",
    )
    server = uvicorn.Server(config)

    tunnel_proc = None
    if is_ephemeral_or_empty_url(settings.mini_app_url):
        tunnel_proc, auto_url = await start_auto_tunnel(settings.api_port)
        if auto_url:
            logger.info("Mini App HTTPS manzili yangilandi: %s", auto_url)

    tasks = [asyncio.create_task(server.serve(), name="fastapi_server")]
    if bot is not None and dp is not None:
        if settings.has_https_mini_app:
            try:
                await bot.set_chat_menu_button(
                    menu_button=MenuButtonWebApp(
                        text="🚀 Ilova",
                        web_app=WebAppInfo(url=settings.mini_app_url),
                    )
                )
            except Exception as exc:
                logger.warning("Failed to set chat menu button: %s", exc)
        logger.info("Starting Telegram Bot polling...")
        tasks.append(
            asyncio.create_task(
                run_bot_polling(bot, dp),
                name="telegram_bot",
            )
        )
    else:
        logger.warning(
            "BOT_TOKEN .env faylida ko'rsatilmagan. Backend API va Mini App ishlamoqda "
            "(http://localhost:%d/miniapp/). Botni yoqish uchun .env ga BOT_TOKEN qo'shing.",
            settings.api_port,
        )

    try:
        await asyncio.gather(*tasks)
    finally:
        scheduler.stop()
        if tunnel_proc is not None:
            try:
                tunnel_proc.terminate()
            except ProcessLookupError:
                pass
        if bot is not None:
            await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(run_platform())
    except KeyboardInterrupt:
        logger.info("UZCURRENCY stopped by user.")
