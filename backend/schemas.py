"""Pydantic schemas for FastAPI endpoints."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class CurrencyOut(BaseModel):
    code: str
    numeric_code: Optional[str] = None
    name_uz: str
    name_ru: Optional[str] = None
    name_en: Optional[str] = None
    nominal: int
    source_type: str
    is_active: bool


class RateOut(BaseModel):
    currency_code: str
    name_uz: str
    name_ru: Optional[str] = None
    name_en: Optional[str] = None
    rate: float
    nominal: int
    diff: float
    diff_percent: float
    rate_date: str
    source: str
    is_manual_override: bool = False
    manual_rate: Optional[float] = None
    manual_note: Optional[str] = None
    fetched_at: datetime
    updated_at: datetime


class ConvertOut(BaseModel):
    amount: float
    from_currency: str
    to_currency: str
    result: float
    uzs_intermediate: float
    unit_rate: float
    from_rate_date: str
    to_rate_date: str
    from_source: str
    to_source: str
    used_manual_override: bool = False


class HistoryPointOut(BaseModel):
    currency_code: str
    rate: float
    nominal: int
    diff: float
    rate_date: str
    source: str
    recorded_at: datetime


class FavoriteCreate(BaseModel):
    currency_code: str = Field(..., min_length=2, max_length=10)


class FavoriteOut(BaseModel):
    currency_code: str
    created_at: datetime


class AlertCreate(BaseModel):
    currency_code: str = Field(..., min_length=2, max_length=10)
    target_currency: str = Field(default="UZS", min_length=2, max_length=10)
    condition: str = Field(..., pattern="^(above|below)$")
    threshold: float = Field(..., gt=0)


class AlertOut(BaseModel):
    id: int
    currency_code: str
    target_currency: str
    condition: str
    threshold: float
    is_active: bool
    triggered_at: Optional[datetime] = None
    created_at: datetime


class UserSettingsUpdate(BaseModel):
    default_currency: Optional[str] = Field(default=None, min_length=2, max_length=10)
    language_code: Optional[str] = Field(default=None, min_length=2, max_length=10)


class OverrideRequest(BaseModel):
    currency_code: str = Field(..., min_length=2, max_length=10)
    enabled: bool
    manual_rate: Optional[float] = Field(default=None, gt=0)
    note: Optional[str] = Field(default=None, max_length=255)


class BlockUserRequest(BaseModel):
    is_blocked: bool


class BroadcastRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=3500)
