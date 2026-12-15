"""Core currency synchronization, conversion, and user helper services."""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import desc
from sqlalchemy.orm import Session

from database.models import (
    ApiSyncLog,
    Currency,
    ExchangeRate,
    RateHistory,
    User,
)
from services.providers import CBUProvider, NormalizedRate, SecondaryProvider


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_base_uzs(db: Session) -> None:
    """Ensure UZS base currency exists so any->UZS and UZS->any conversions work uniformly."""
    uzs = db.query(Currency).filter(Currency.code == "UZS").first()
    if not uzs:
        uzs = Currency(
            code="UZS",
            numeric_code="860",
            name_uz="O'zbekiston so'mi",
            name_ru="Узбекский сум",
            name_en="Uzbekistan Sum",
            nominal=1,
            source_type="base",
            is_active=True,
        )
        db.add(uzs)
        db.flush()

    uzs_rate = db.query(ExchangeRate).filter(ExchangeRate.currency_code == "UZS").first()
    if not uzs_rate:
        uzs_rate = ExchangeRate(
            currency_code="UZS",
            rate=1.0,
            nominal=1,
            diff=0.0,
            diff_percent=0.0,
            rate_date="BASE",
            source="Base Currency (UZS)",
        )
        db.add(uzs_rate)
        db.flush()


def _upsert_rates(db: Session, items: List[NormalizedRate]) -> Tuple[int, int]:
    """
    Upsert normalized rates into currencies, exchange_rates, and rate_history.
    Returns (updated_count, total_processed).
    """
    updated = 0
    now = utcnow()

    for item in items:
        currency = db.query(Currency).filter(Currency.code == item.code).first()
        if not currency:
            currency = Currency(
                code=item.code,
                numeric_code=item.numeric_code,
                name_uz=item.name_uz,
                name_ru=item.name_ru,
                name_en=item.name_en,
                nominal=item.nominal,
                source_type=item.source_type,
                is_active=True,
            )
            db.add(currency)
            db.flush()
        else:
            currency.name_uz = item.name_uz or currency.name_uz
            currency.name_ru = item.name_ru or currency.name_ru
            currency.name_en = item.name_en or currency.name_en
            currency.nominal = item.nominal
            currency.updated_at = now

        prev_rate_val = item.rate - item.diff
        diff_percent = round((item.diff / prev_rate_val) * 100, 4) if prev_rate_val > 0 else 0.0

        existing = db.query(ExchangeRate).filter(ExchangeRate.currency_code == item.code).first()
        changed = False
        if not existing:
            existing = ExchangeRate(
                currency_code=item.code,
                rate=item.rate,
                nominal=item.nominal,
                diff=item.diff,
                diff_percent=diff_percent,
                rate_date=item.rate_date,
                source=item.source,
                fetched_at=now,
                updated_at=now,
            )
            db.add(existing)
            changed = True
        else:
            # Always update fetched_at to record successful check
            existing.fetched_at = now
            # Only record actual change if rate, nominal, or official date changed
            if (
                abs(existing.rate - item.rate) > 1e-9
                or existing.nominal != item.nominal
                or existing.rate_date != item.rate_date
            ):
                existing.rate = item.rate
                existing.nominal = item.nominal
                existing.diff = item.diff
                existing.diff_percent = diff_percent
                existing.rate_date = item.rate_date
                existing.source = item.source
                existing.updated_at = now
                changed = True

        if changed:
            updated += 1
            hist = (
                db.query(RateHistory)
                .filter(
                    RateHistory.currency_code == item.code,
                    RateHistory.rate_date == item.rate_date,
                    RateHistory.source == item.source,
                )
                .first()
            )
            if not hist:
                db.add(
                    RateHistory(
                        currency_code=item.code,
                        rate=item.rate,
                        nominal=item.nominal,
                        diff=item.diff,
                        rate_date=item.rate_date,
                        source=item.source,
                        recorded_at=now,
                    )
                )
            else:
                hist.rate = item.rate
                hist.nominal = item.nominal
                hist.diff = item.diff
                hist.recorded_at = now

    return updated, len(items)


async def sync_all_rates(
    db: Session,
    cbu_provider: Optional[CBUProvider] = None,
    secondary_provider: Optional[SecondaryProvider] = None,
) -> Dict[str, Any]:
    """
    Sync rates from CBU (primary) and optional secondary provider.
    Preserves last known rates on failure and logs sync outcome.
    """
    ensure_base_uzs(db)
    cbu = cbu_provider or CBUProvider()
    secondary = secondary_provider or SecondaryProvider()

    summary: Dict[str, Any] = {
        "cbu": {"status": "skipped", "updated": 0, "total": 0},
        "secondary": {"status": "skipped", "updated": 0, "total": 0},
    }

    cbu_codes: set[str] = set()
    t0 = time.monotonic()
    try:
        cbu_items = await cbu.fetch_rates()
        cbu_codes = {item.code for item in cbu_items}
        updated, total = _upsert_rates(db, cbu_items)
        status = "success" if updated > 0 else "no_change"
        duration_ms = int((time.monotonic() - t0) * 1000)
        db.add(
            ApiSyncLog(
                provider="CBU",
                status=status,
                records_updated=updated,
                duration_ms=duration_ms,
            )
        )
        db.commit()
        summary["cbu"] = {"status": status, "updated": updated, "total": total}
    except Exception as exc:
        db.rollback()
        duration_ms = int((time.monotonic() - t0) * 1000)
        db.add(
            ApiSyncLog(
                provider="CBU",
                status="error",
                records_updated=0,
                error_message=str(exc)[:500],
                duration_ms=duration_ms,
            )
        )
        db.commit()
        summary["cbu"] = {"status": "error", "error": str(exc), "updated": 0, "total": 0}

    if secondary.is_configured:
        t1 = time.monotonic()
        try:
            sec_items = await secondary.fetch_rates()
            # Only add currencies not covered by CBU
            filtered = [item for item in sec_items if item.code not in cbu_codes]
            updated, total = _upsert_rates(db, filtered)
            status = "success" if updated > 0 else "no_change"
            duration_ms = int((time.monotonic() - t1) * 1000)
            db.add(
                ApiSyncLog(
                    provider="SecondaryAPI",
                    status=status,
                    records_updated=updated,
                    duration_ms=duration_ms,
                )
            )
            db.commit()
            summary["secondary"] = {"status": status, "updated": updated, "total": total}
        except Exception as exc:
            db.rollback()
            duration_ms = int((time.monotonic() - t1) * 1000)
            db.add(
                ApiSyncLog(
                    provider="SecondaryAPI",
                    status="error",
                    records_updated=0,
                    error_message=str(exc)[:500],
                    duration_ms=duration_ms,
                )
            )
            db.commit()
            summary["secondary"] = {"status": "error", "error": str(exc), "updated": 0, "total": 0}

    return summary


def convert_currency(
    db: Session,
    amount: float,
    from_code: str,
    to_code: str,
    use_manual_override: bool = False,
) -> Dict[str, Any]:
    """
    Convert amount from any supported currency to any other using UZS as intermediate:
    uzs_amount = amount * source_rate / source_nominal
    target_amount = uzs_amount / target_rate * target_nominal
    """
    if amount < 0:
        raise ValueError("Miqdor manfiy bo'lishi mumkin emas")

    src_code = from_code.strip().upper()
    dst_code = to_code.strip().upper()

    src_row = db.query(ExchangeRate).filter(ExchangeRate.currency_code == src_code).first()
    dst_row = db.query(ExchangeRate).filter(ExchangeRate.currency_code == dst_code).first()

    if not src_row:
        raise LookupError(f"Manba valyuta topilmadi: {src_code}")
    if not dst_row:
        raise LookupError(f"Maqsad valyuta topilmadi: {dst_code}")

    src_rate = (
        src_row.manual_rate
        if (use_manual_override and src_row.is_manual_override and src_row.manual_rate)
        else src_row.rate
    )
    dst_rate = (
        dst_row.manual_rate
        if (use_manual_override and dst_row.is_manual_override and dst_row.manual_rate)
        else dst_row.rate
    )

    uzs_amount = amount * (src_rate / src_row.nominal)
    result = (uzs_amount / dst_rate) * dst_row.nominal
    unit_rate = (src_rate / src_row.nominal) / (dst_rate / dst_row.nominal)

    return {
        "amount": amount,
        "from_currency": src_code,
        "to_currency": dst_code,
        "result": round(result, 4),
        "uzs_intermediate": round(uzs_amount, 4),
        "unit_rate": round(unit_rate, 6),
        "from_rate_date": src_row.rate_date,
        "to_rate_date": dst_row.rate_date,
        "from_source": src_row.source,
        "to_source": dst_row.source,
        "used_manual_override": bool(
            use_manual_override and (src_row.is_manual_override or dst_row.is_manual_override)
        ),
    }


def get_or_create_user(
    db: Session,
    telegram_id: int,
    username: Optional[str] = None,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    language_code: str = "uz",
) -> User:
    user = db.query(User).filter(User.telegram_id == telegram_id).first()
    now = utcnow()
    if not user:
        user = User(
            telegram_id=telegram_id,
            username=username,
            first_name=first_name,
            last_name=last_name,
            language_code=language_code or "uz",
            last_seen_at=now,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    else:
        user.username = username or user.username
        user.first_name = first_name or user.first_name
        user.last_name = last_name or user.last_name
        user.last_seen_at = now
        db.commit()
        db.refresh(user)
    return user


def get_latest_sync_info(db: Session) -> Optional[ApiSyncLog]:
    return db.query(ApiSyncLog).order_by(desc(ApiSyncLog.synced_at)).first()
