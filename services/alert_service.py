"""Price alert evaluation and Telegram notification dispatch."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, List, Optional

from sqlalchemy.orm import Session

from database.models import Alert, ExchangeRate, User
from services.currency_service import convert_currency

logger = logging.getLogger(__name__)


async def evaluate_and_dispatch_alerts(
    db: Session,
    bot: Optional[Any] = None,
) -> List[int]:
    """
    Evaluate all active alerts against current official exchange rates.
    Returns list of triggered alert IDs.
    """
    active_alerts = db.query(Alert).filter(Alert.is_active.is_(True)).all()
    if not active_alerts:
        return []

    triggered_ids: List[int] = []
    now = datetime.now(timezone.utc)

    for alert in active_alerts:
        user: Optional[User] = db.query(User).filter(User.id == alert.user_id).first()
        if not user or user.is_blocked:
            continue

        try:
            conv = convert_currency(
                db,
                amount=1.0,
                from_code=alert.currency_code,
                to_code=alert.target_currency,
                use_manual_override=False,
            )
            current_value = conv["result"]
        except (LookupError, ValueError):
            continue

        hit = (
            (alert.condition == "above" and current_value >= alert.threshold)
            or (alert.condition == "below" and current_value <= alert.threshold)
        )
        if not hit:
            continue

        alert.is_active = False
        alert.triggered_at = now
        triggered_ids.append(alert.id)

        rate_row = (
            db.query(ExchangeRate)
            .filter(ExchangeRate.currency_code == alert.currency_code)
            .first()
        )
        rate_date = rate_row.rate_date if rate_row else "-"

        if bot is not None:
            cond_text = "oshdi" if alert.condition == "above" else "pasaydi"
            text = (
                f"🔔 <b>Kurs bildirishnomasi!</b>\n\n"
                f"1 {alert.currency_code} = <b>{current_value:,.2f} {alert.target_currency}</b>\n"
                f"Siz belgilagan chegara ({alert.threshold:,.2f} {alert.target_currency}) dan {cond_text}.\n"
                f"📅 Kurs sanasi: {rate_date}\n"
                f"🏦 Manba: O'zbekiston Markaziy banki"
            )
            try:
                await bot.send_message(chat_id=user.telegram_id, text=text, parse_mode="HTML")
            except Exception as exc:
                logger.warning("Failed to send alert %s to user %s: %s", alert.id, user.telegram_id, exc)

    if triggered_ids:
        db.commit()

    return triggered_ids
