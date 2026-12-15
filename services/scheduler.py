"""APScheduler background job for periodic CBU sync and alert evaluation."""
from __future__ import annotations

import logging
from typing import Any, Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config import get_settings
from database.session import SessionLocal
from services.alert_service import evaluate_and_dispatch_alerts
from services.currency_service import sync_all_rates

logger = logging.getLogger(__name__)


class CurrencyScheduler:
    """Manages periodic rate synchronization and alert checks."""

    def __init__(self, bot: Optional[Any] = None) -> None:
        self.settings = get_settings()
        self.bot = bot
        self.scheduler = AsyncIOScheduler(timezone="Asia/Tashkent")

    async def run_sync_job(self) -> None:
        db = SessionLocal()
        try:
            result = await sync_all_rates(db)
            logger.info("Scheduled sync completed: %s", result)
            triggered = await evaluate_and_dispatch_alerts(db, bot=self.bot)
            if triggered:
                logger.info("Triggered alerts: %s", triggered)
        except Exception as exc:
            logger.exception("Scheduled sync failed: %s", exc)
        finally:
            db.close()

    def start(self) -> None:
        self.scheduler.add_job(
            self.run_sync_job,
            "interval",
            minutes=self.settings.sync_interval_minutes,
            id="cbu_rate_sync",
            replace_existing=True,
        )
        self.scheduler.start()
        logger.info(
            "CurrencyScheduler started (interval=%d min)",
            self.settings.sync_interval_minutes,
        )

    def stop(self) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
