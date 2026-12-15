"""Protected Admin API routes."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.deps import get_current_admin
from backend.schemas import BlockUserRequest, BroadcastRequest, OverrideRequest
from config import get_settings
from database.models import (
    AdminLog,
    Alert,
    ApiSyncLog,
    Currency,
    ExchangeRate,
    User,
)
from database.session import get_db
from services.currency_service import sync_all_rates

admin_router = APIRouter(prefix="/api/admin", tags=["Admin API"])


@admin_router.get("/stats")
def get_admin_stats(
    admin_id: int = Depends(get_current_admin),  # noqa: ARG001
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    day_ago = now - timedelta(days=1)

    total_users = db.query(User).count()
    active_users_24h = db.query(User).filter(User.last_seen_at >= day_ago).count()
    blocked_users = db.query(User).filter(User.is_blocked.is_(True)).count()
    currencies_count = db.query(Currency).filter(Currency.is_active.is_(True)).count()
    active_alerts = db.query(Alert).filter(Alert.is_active.is_(True)).count()
    triggered_alerts = db.query(Alert).filter(Alert.triggered_at.isnot(None)).count()
    last_sync = db.query(ApiSyncLog).order_by(desc(ApiSyncLog.synced_at)).first()
    error_count_24h = (
        db.query(ApiSyncLog)
        .filter(ApiSyncLog.status == "error", ApiSyncLog.synced_at >= day_ago)
        .count()
    )

    settings = get_settings()
    return {
        "users": {
            "total": total_users,
            "active_24h": active_users_24h,
            "blocked": blocked_users,
        },
        "currencies_count": currencies_count,
        "alerts": {
            "active": active_alerts,
            "triggered": triggered_alerts,
        },
        "api": {
            "cbu_url": settings.cbu_api_url,
            "secondary_configured": bool(settings.secondary_api_key),
            "sync_interval_minutes": settings.sync_interval_minutes,
            "errors_24h": error_count_24h,
            "last_sync": {
                "provider": last_sync.provider,
                "status": last_sync.status,
                "records_updated": last_sync.records_updated,
                "error_message": last_sync.error_message,
                "duration_ms": last_sync.duration_ms,
                "synced_at": last_sync.synced_at.isoformat(),
            }
            if last_sync
            else None,
        },
    }


@admin_router.get("/users")
def list_users(
    admin_id: int = Depends(get_current_admin),  # noqa: ARG001
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    users = db.query(User).order_by(desc(User.last_seen_at)).limit(200).all()
    return [
        {
            "id": u.id,
            "telegram_id": u.telegram_id,
            "username": u.username,
            "first_name": u.first_name,
            "last_name": u.last_name,
            "default_currency": u.default_currency,
            "is_blocked": u.is_blocked,
            "created_at": u.created_at.isoformat(),
            "last_seen_at": u.last_seen_at.isoformat(),
        }
        for u in users
    ]


@admin_router.post("/users/{telegram_id}/block")
def block_or_unblock_user(
    telegram_id: int,
    payload: BlockUserRequest,
    admin_id: int = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    user = db.query(User).filter(User.telegram_id == telegram_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Foydalanuvchi topilmadi")

    user.is_blocked = payload.is_blocked
    db.add(
        AdminLog(
            admin_telegram_id=admin_id,
            action="block_user" if payload.is_blocked else "unblock_user",
            target=str(telegram_id),
            details=f"is_blocked={payload.is_blocked}",
        )
    )
    db.commit()
    return {"telegram_id": telegram_id, "is_blocked": user.is_blocked}


@admin_router.post("/override")
def set_manual_override(
    payload: OverrideRequest,
    admin_id: int = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    Set or clear a separate MANUAL OVERRIDE rate.
    Official CBU rate is preserved untouched.
    """
    code = payload.currency_code.strip().upper()
    rate_row = db.query(ExchangeRate).filter(ExchangeRate.currency_code == code).first()
    if not rate_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Valyuta topilmadi: {code}")

    if payload.enabled and not payload.manual_rate:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Manual override yoqish uchun manual_rate kiritilishi shart",
        )

    now = datetime.now(timezone.utc)
    rate_row.is_manual_override = payload.enabled
    rate_row.manual_rate = payload.manual_rate if payload.enabled else None
    rate_row.manual_note = payload.note if payload.enabled else None
    rate_row.manual_updated_by = admin_id
    rate_row.manual_updated_at = now

    db.add(
        AdminLog(
            admin_telegram_id=admin_id,
            action="manual_override",
            target=code,
            details=f"enabled={payload.enabled}, manual_rate={payload.manual_rate}, note={payload.note}",
        )
    )
    db.commit()
    return {
        "currency_code": code,
        "official_rate": rate_row.rate,
        "is_manual_override": rate_row.is_manual_override,
        "manual_rate": rate_row.manual_rate,
        "manual_note": rate_row.manual_note,
    }


@admin_router.post("/sync")
async def trigger_manual_sync(
    admin_id: int = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    result = await sync_all_rates(db)
    db.add(
        AdminLog(
            admin_telegram_id=admin_id,
            action="manual_sync",
            target="CBU",
            details=str(result),
        )
    )
    db.commit()
    return result


@admin_router.get("/logs")
def get_admin_logs(
    admin_id: int = Depends(get_current_admin),  # noqa: ARG001
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    admin_logs = db.query(AdminLog).order_by(desc(AdminLog.created_at)).limit(50).all()
    sync_logs = db.query(ApiSyncLog).order_by(desc(ApiSyncLog.synced_at)).limit(50).all()
    return {
        "admin_logs": [
            {
                "id": l.id,
                "admin_telegram_id": l.admin_telegram_id,
                "action": l.action,
                "target": l.target,
                "details": l.details,
                "created_at": l.created_at.isoformat(),
            }
            for l in admin_logs
        ],
        "sync_logs": [
            {
                "id": s.id,
                "provider": s.provider,
                "status": s.status,
                "records_updated": s.records_updated,
                "error_message": s.error_message,
                "duration_ms": s.duration_ms,
                "synced_at": s.synced_at.isoformat(),
            }
            for s in sync_logs
        ],
    }


@admin_router.post("/broadcast")
async def broadcast_message(
    payload: BroadcastRequest,
    request: Request,
    admin_id: int = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    bot = getattr(request.app.state, "bot", None)
    users = db.query(User).filter(User.is_blocked.is_(False), User.is_active.is_(True)).all()
    sent = 0
    failed = 0

    if bot is not None:
        for u in users:
            try:
                await bot.send_message(chat_id=u.telegram_id, text=payload.message)
                sent += 1
            except Exception:
                failed += 1

    db.add(
        AdminLog(
            admin_telegram_id=admin_id,
            action="broadcast",
            target=f"{len(users)} users",
            details=f"sent={sent}, failed={failed}",
        )
    )
    db.commit()
    return {
        "bot_active": bot is not None,
        "total_targets": len(users),
        "sent": sent,
        "failed": failed,
    }
