"""Public & authenticated Mini App REST API routes."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.deps import get_current_user
from backend.schemas import (
    AlertCreate,
    AlertOut,
    ConvertOut,
    CurrencyOut,
    FavoriteCreate,
    FavoriteOut,
    HistoryPointOut,
    RateOut,
    UserSettingsUpdate,
)
from database.models import (
    Alert,
    Currency,
    ExchangeRate,
    Favorite,
    RateHistory,
    User,
)
from database.session import get_db
from services.currency_service import convert_currency, get_latest_sync_info

router = APIRouter(prefix="/api", tags=["Currency API"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Service health, database status, and last CBU sync metadata."""
    last_sync = get_latest_sync_info(db)
    total_currencies = db.query(Currency).filter(Currency.is_active.is_(True)).count()
    return {
        "status": "ok",
        "service": "UZCURRENCY",
        "currencies_count": total_currencies,
        "last_sync": {
            "provider": last_sync.provider,
            "status": last_sync.status,
            "records_updated": last_sync.records_updated,
            "synced_at": last_sync.synced_at.isoformat(),
            "error_message": last_sync.error_message,
        }
        if last_sync
        else None,
    }


@router.get("/miniapp/bootstrap")
def miniapp_bootstrap(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Single-request bootstrap for Mini App: health + rates + USD history."""
    health = health_check(db)
    rates = [r.model_dump() for r in list_rates(search=None, include_base=False, db=db)]
    usd_history = [h.model_dump() for h in get_history("USD", limit=30, db=db)]
    return {
        "health": health,
        "rates": rates,
        "usd_history": usd_history,
    }


@router.get("/currencies", response_model=List[CurrencyOut])
def list_currencies(
    active_only: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> List[CurrencyOut]:
    """Return all dynamically discovered currencies."""
    query = db.query(Currency)
    if active_only:
        query = query.filter(Currency.is_active.is_(True))
    rows = query.order_by(Currency.code.asc()).all()
    return [
        CurrencyOut(
            code=r.code,
            numeric_code=r.numeric_code,
            name_uz=r.name_uz,
            name_ru=r.name_ru,
            name_en=r.name_en,
            nominal=r.nominal,
            source_type=r.source_type,
            is_active=r.is_active,
        )
        for r in rows
    ]


def _serialize_rate(rate: ExchangeRate, currency: Currency) -> RateOut:
    return RateOut(
        currency_code=rate.currency_code,
        name_uz=currency.name_uz,
        name_ru=currency.name_ru,
        name_en=currency.name_en,
        rate=rate.rate,
        nominal=rate.nominal,
        diff=rate.diff,
        diff_percent=rate.diff_percent,
        rate_date=rate.rate_date,
        source=rate.source,
        is_manual_override=rate.is_manual_override,
        manual_rate=rate.manual_rate if rate.is_manual_override else None,
        manual_note=rate.manual_note if rate.is_manual_override else None,
        fetched_at=rate.fetched_at,
        updated_at=rate.updated_at,
    )


@router.get("/rates", response_model=List[RateOut])
def list_rates(
    search: Optional[str] = None,
    include_base: bool = False,
    db: Session = Depends(get_db),
) -> List[RateOut]:
    """Return latest official exchange rates."""
    query = (
        db.query(ExchangeRate, Currency)
        .join(Currency, ExchangeRate.currency_code == Currency.code)
        .filter(Currency.is_active.is_(True))
    )
    if not include_base:
        query = query.filter(ExchangeRate.currency_code != "UZS")
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            (Currency.code.ilike(term))
            | (Currency.name_uz.ilike(term))
            | (Currency.name_en.ilike(term))
            | (Currency.name_ru.ilike(term))
        )
    rows = query.order_by(ExchangeRate.currency_code.asc()).all()
    return [_serialize_rate(rate, ccy) for rate, ccy in rows]


@router.get("/rates/{currency}", response_model=RateOut)
def get_rate(currency: str, db: Session = Depends(get_db)) -> RateOut:
    """Return official rate for a single currency code."""
    code = currency.strip().upper()
    row = (
        db.query(ExchangeRate, Currency)
        .join(Currency, ExchangeRate.currency_code == Currency.code)
        .filter(ExchangeRate.currency_code == code)
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Valyuta topilmadi: {code}",
        )
    rate, ccy = row
    return _serialize_rate(rate, ccy)


@router.get("/convert", response_model=ConvertOut)
def convert(
    amount: float = Query(..., ge=0, description="Konvertatsiya qilinadigan summa"),
    from_currency: str = Query(..., alias="from", min_length=2, max_length=10),
    to_currency: str = Query(..., alias="to", min_length=2, max_length=10),
    use_manual: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> ConvertOut:
    """Convert any supported currency to any other via UZS intermediate."""
    try:
        res = convert_currency(
            db,
            amount=amount,
            from_code=from_currency,
            to_code=to_currency,
            use_manual_override=use_manual,
        )
        return ConvertOut(**res)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/history/{currency}", response_model=List[HistoryPointOut])
def get_history(
    currency: str,
    limit: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
) -> List[HistoryPointOut]:
    """Return historical official rates for charting."""
    code = currency.strip().upper()
    rows = (
        db.query(RateHistory)
        .filter(RateHistory.currency_code == code)
        .order_by(desc(RateHistory.recorded_at))
        .limit(limit)
        .all()
    )
    if not rows:
        exists = db.query(Currency).filter(Currency.code == code).first()
        if not exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Valyuta topilmadi: {code}",
            )
        return []
    return [
        HistoryPointOut(
            currency_code=r.currency_code,
            rate=r.rate,
            nominal=r.nominal,
            diff=r.diff,
            rate_date=r.rate_date,
            source=r.source,
            recorded_at=r.recorded_at,
        )
        for r in reversed(rows)
    ]


@router.get("/favorites", response_model=List[FavoriteOut])
def list_favorites(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[FavoriteOut]:
    rows = (
        db.query(Favorite)
        .filter(Favorite.user_id == user.id)
        .order_by(Favorite.created_at.desc())
        .all()
    )
    return [FavoriteOut(currency_code=r.currency_code, created_at=r.created_at) for r in rows]


@router.post("/favorites", response_model=FavoriteOut, status_code=status.HTTP_201_CREATED)
def add_favorite(
    payload: FavoriteCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FavoriteOut:
    code = payload.currency_code.strip().upper()
    ccy = db.query(Currency).filter(Currency.code == code).first()
    if not ccy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Valyuta topilmadi: {code}")

    existing = (
        db.query(Favorite)
        .filter(Favorite.user_id == user.id, Favorite.currency_code == code)
        .first()
    )
    if existing:
        return FavoriteOut(currency_code=existing.currency_code, created_at=existing.created_at)

    fav = Favorite(user_id=user.id, currency_code=code)
    db.add(fav)
    db.commit()
    db.refresh(fav)
    return FavoriteOut(currency_code=fav.currency_code, created_at=fav.created_at)


@router.delete("/favorites/{currency}")
def remove_favorite(
    currency: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    code = currency.strip().upper()
    fav = (
        db.query(Favorite)
        .filter(Favorite.user_id == user.id, Favorite.currency_code == code)
        .first()
    )
    if not fav:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sevimli valyuta topilmadi")
    db.delete(fav)
    db.commit()
    return {"deleted": True, "currency_code": code}


@router.get("/alerts", response_model=List[AlertOut])
def list_alerts(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[AlertOut]:
    rows = (
        db.query(Alert)
        .filter(Alert.user_id == user.id)
        .order_by(Alert.created_at.desc())
        .all()
    )
    return [
        AlertOut(
            id=r.id,
            currency_code=r.currency_code,
            target_currency=r.target_currency,
            condition=r.condition,
            threshold=r.threshold,
            is_active=r.is_active,
            triggered_at=r.triggered_at,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/alerts", response_model=AlertOut, status_code=status.HTTP_201_CREATED)
def create_alert(
    payload: AlertCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertOut:
    src = payload.currency_code.strip().upper()
    dst = payload.target_currency.strip().upper()
    if not db.query(Currency).filter(Currency.code == src).first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Valyuta topilmadi: {src}")
    if not db.query(Currency).filter(Currency.code == dst).first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Valyuta topilmadi: {dst}")

    alert = Alert(
        user_id=user.id,
        currency_code=src,
        target_currency=dst,
        condition=payload.condition,
        threshold=payload.threshold,
        is_active=True,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return AlertOut(
        id=alert.id,
        currency_code=alert.currency_code,
        target_currency=alert.target_currency,
        condition=alert.condition,
        threshold=alert.threshold,
        is_active=alert.is_active,
        triggered_at=alert.triggered_at,
        created_at=alert.created_at,
    )


@router.delete("/alerts/{alert_id}")
def delete_alert(
    alert_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    alert = db.query(Alert).filter(Alert.id == alert_id, Alert.user_id == user.id).first()
    if not alert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bildirishnoma topilmadi")
    db.delete(alert)
    db.commit()
    return {"deleted": True, "id": alert_id}


@router.get("/settings")
def get_user_settings(user: User = Depends(get_current_user)) -> Dict[str, Any]:
    return {
        "telegram_id": user.telegram_id,
        "default_currency": user.default_currency,
        "language_code": user.language_code,
    }


@router.post("/settings")
def update_user_settings(
    payload: UserSettingsUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    if payload.default_currency:
        code = payload.default_currency.strip().upper()
        if not db.query(Currency).filter(Currency.code == code).first():
            raise HTTPException(status_code=404, detail=f"Valyuta topilmadi: {code}")
        user.default_currency = code
    if payload.language_code:
        user.language_code = payload.language_code.strip().lower()
    db.commit()
    db.refresh(user)
    return {
        "telegram_id": user.telegram_id,
        "default_currency": user.default_currency,
        "language_code": user.language_code,
    }
