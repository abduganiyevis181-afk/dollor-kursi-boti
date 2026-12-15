"""Telegram bot initialization and polling runner."""
from __future__ import annotations

import logging
from typing import Optional

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from bot.handlers import router as bot_router
from config import get_settings

logger = logging.getLogger(__name__)


def create_bot_and_dispatcher() -> tuple[Optional[Bot], Optional[Dispatcher]]:
    settings = get_settings()
    if not settings.has_valid_bot_token:
        logger.warning("BOT_TOKEN is missing or invalid; Telegram bot polling will not start.")
        return None, None

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(bot_router)
    return bot, dp
