"""SQLAlchemy ORM models for all 8 UZCURRENCY tables."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False, index=True)
    username = Column(String(128), nullable=True)
    first_name = Column(String(128), nullable=True)
    last_name = Column(String(128), nullable=True)
    language_code = Column(String(16), default="uz", nullable=False)
    default_currency = Column(String(10), default="USD", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    is_blocked = Column(Boolean, default=False, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_seen_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    favorites = relationship("Favorite", back_populates="user", cascade="all, delete-orphan")
    alerts = relationship("Alert", back_populates="user", cascade="all, delete-orphan")


class Currency(Base):
    __tablename__ = "currencies"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(10), unique=True, nullable=False, index=True)
    numeric_code = Column(String(10), nullable=True)
    name_uz = Column(String(128), nullable=False)
    name_ru = Column(String(128), nullable=True)
    name_en = Column(String(128), nullable=True)
    nominal = Column(Integer, default=1, nullable=False)
    source_type = Column(String(32), default="cbu", nullable=False)  # 'cbu', 'secondary', 'base'
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    rate = relationship("ExchangeRate", back_populates="currency", uselist=False, cascade="all, delete-orphan")


class ExchangeRate(Base):
    __tablename__ = "exchange_rates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    currency_code = Column(
        String(10),
        ForeignKey("currencies.code", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    rate = Column(Float, nullable=False)
    nominal = Column(Integer, default=1, nullable=False)
    diff = Column(Float, default=0.0, nullable=False)
    diff_percent = Column(Float, default=0.0, nullable=False)
    rate_date = Column(String(32), nullable=False, index=True)
    source = Column(String(64), default="CBU", nullable=False)

    # Separate manual override fields so official CBU rate is never overwritten or mixed
    is_manual_override = Column(Boolean, default=False, nullable=False)
    manual_rate = Column(Float, nullable=True)
    manual_note = Column(String(255), nullable=True)
    manual_updated_by = Column(BigInteger, nullable=True)
    manual_updated_at = Column(DateTime(timezone=True), nullable=True)

    fetched_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    currency = relationship("Currency", back_populates="rate")


class RateHistory(Base):
    __tablename__ = "rate_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    currency_code = Column(String(10), nullable=False, index=True)
    rate = Column(Float, nullable=False)
    nominal = Column(Integer, default=1, nullable=False)
    diff = Column(Float, default=0.0, nullable=False)
    rate_date = Column(String(32), nullable=False, index=True)
    source = Column(String(64), default="CBU", nullable=False)
    recorded_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("currency_code", "rate_date", "source", name="uq_history_currency_date_source"),
        Index("ix_history_currency_recorded", "currency_code", "recorded_at"),
    )


class Favorite(Base):
    __tablename__ = "favorites"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    currency_code = Column(String(10), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="favorites")

    __table_args__ = (
        UniqueConstraint("user_id", "currency_code", name="uq_favorite_user_currency"),
    )


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    currency_code = Column(String(10), nullable=False, index=True)
    target_currency = Column(String(10), default="UZS", nullable=False)
    condition = Column(String(16), nullable=False)  # 'above' or 'below'
    threshold = Column(Float, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    triggered_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="alerts")

    __table_args__ = (
        Index("ix_alerts_active_currency", "is_active", "currency_code"),
    )


class AdminLog(Base):
    __tablename__ = "admin_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    admin_telegram_id = Column(BigInteger, nullable=False, index=True)
    action = Column(String(64), nullable=False, index=True)
    target = Column(String(128), nullable=True)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ApiSyncLog(Base):
    __tablename__ = "api_sync_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    provider = Column(String(64), nullable=False, index=True)
    status = Column(String(32), nullable=False, index=True)  # 'success', 'no_change', 'error'
    records_updated = Column(Integer, default=0, nullable=False)
    error_message = Column(Text, nullable=True)
    duration_ms = Column(Integer, default=0, nullable=False)
    synced_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
