"""Authentication and authorization dependencies for FastAPI."""
from __future__ import annotations

from typing import Optional

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from config import get_settings
from database.models import User
from database.session import get_db
from services.auth_service import is_admin_telegram_id, verify_telegram_init_data
from services.currency_service import get_or_create_user


def get_current_user(
    x_telegram_init_data: Optional[str] = Header(default=None, alias="X-Telegram-Init-Data"),
    db: Session = Depends(get_db),
) -> User:
    """Authenticate Mini App user via verified Telegram WebApp initData."""
    if not x_telegram_init_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Telegram initData talab qilinadi (X-Telegram-Init-Data)",
        )
    try:
        verified = verify_telegram_init_data(x_telegram_init_data)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Telegram autentifikatsiya xatosi: {exc}",
        ) from exc

    tg_user = verified.get("user") or {}
    tg_id = tg_user.get("id")
    if not tg_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Foydalanuvchi ID topilmadi",
        )

    user = get_or_create_user(
        db,
        telegram_id=int(tg_id),
        username=tg_user.get("username"),
        first_name=tg_user.get("first_name"),
        last_name=tg_user.get("last_name"),
        language_code=tg_user.get("language_code", "uz"),
    )
    if user.is_blocked:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Foydalanuvchi bloklangan",
        )
    return user


def get_current_admin(
    x_telegram_init_data: Optional[str] = Header(default=None, alias="X-Telegram-Init-Data"),
    x_admin_key: Optional[str] = Header(default=None, alias="X-Admin-Key"),
    db: Session = Depends(get_db),
) -> int:
    """Verify admin identity via Telegram initData (ADMIN_IDS) or configured ADMIN_API_KEY."""
    settings = get_settings()

    if x_admin_key and settings.admin_api_key and x_admin_key == settings.admin_api_key:
        return settings.admin_ids[0] if settings.admin_ids else 0

    if x_telegram_init_data:
        try:
            verified = verify_telegram_init_data(x_telegram_init_data)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Admin initData xatosi: {exc}",
            ) from exc
        tg_user = verified.get("user") or {}
        tg_id = tg_user.get("id")
        if tg_id and is_admin_telegram_id(int(tg_id)):
            get_or_create_user(
                db,
                telegram_id=int(tg_id),
                username=tg_user.get("username"),
                first_name=tg_user.get("first_name"),
                last_name=tg_user.get("last_name"),
            )
            return int(tg_id)

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Admin ruxsati talab qilinadi",
    )
