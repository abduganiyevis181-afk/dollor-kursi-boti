"""Comprehensive integration and unit tests for UZCURRENCY."""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

from backend.app import create_app
from bot.handlers import router as bot_router
from bot.keyboards import main_menu_keyboard
from config import get_settings
from database.models import Alert, ApiSyncLog, Base, ExchangeRate
from database.session import get_db
from services.alert_service import evaluate_and_dispatch_alerts
from services.auth_service import verify_telegram_init_data
from services.currency_service import convert_currency, get_or_create_user, sync_all_rates
from services.providers import CBUProvider, NormalizedRate


@pytest.fixture()
def db_session(tmp_path):
    db_file = tmp_path / "test_currency.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()
    try:
        yield db, engine
    finally:
        db.close()
        engine.dispose()


def _make_signed_init_data(bot_token: str, user_id: int = 999001, username: str = "testuser") -> str:
    user_json = json.dumps({"id": user_id, "first_name": "Test", "username": username})
    params = {
        "auth_date": str(int(time.time())),
        "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
        "user": user_json,
    }
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    sig = hmac.new(secret, data_check.encode("utf-8"), hashlib.sha256).hexdigest()
    params["hash"] = sig
    return urlencode(params)


class _MockCBUProvider(CBUProvider):
    def __init__(self, items):
        self._items = items

    async def fetch_rates(self):
        return self._items


class _FailingCBUProvider(CBUProvider):
    async def fetch_rates(self):
        raise RuntimeError("Simulated CBU network outage")


def test_all_eight_tables_created(db_session):
    _, engine = db_session
    tables = set(inspect(engine).get_table_names())
    expected = {
        "users",
        "currencies",
        "exchange_rates",
        "rate_history",
        "favorites",
        "alerts",
        "admin_logs",
        "api_sync_logs",
    }
    assert expected.issubset(tables)


@pytest.mark.asyncio
async def test_live_cbu_api_connectivity():
    provider = CBUProvider(timeout=15.0)
    rates = await provider.fetch_rates()
    assert len(rates) > 20
    codes = {r.code for r in rates}
    assert {"USD", "EUR", "RUB", "GBP", "KZT"}.issubset(codes)


@pytest.mark.asyncio
async def test_sync_change_detection_and_fallback(db_session):
    db, _ = db_session
    sample = [
        NormalizedRate("USD", "840", "AQSH dollari", "Доллар США", "US Dollar", 1, 12800.0, 25.0, "04.12.2026", "CBU", "cbu"),
        NormalizedRate("EUR", "978", "Yevro", "Евро", "Euro", 1, 13600.0, -15.0, "04.12.2026", "CBU", "cbu"),
        NormalizedRate("JPY", "392", "Yaponiya iyenasi", "Японская иена", "Japan Yen", 10, 850.0, 2.0, "04.12.2026", "CBU", "cbu"),
    ]

    res1 = await sync_all_rates(db, cbu_provider=_MockCBUProvider(sample))
    assert res1["cbu"]["status"] == "success"
    assert res1["cbu"]["updated"] == 3

    # Second sync with identical rates -> no_change
    res2 = await sync_all_rates(db, cbu_provider=_MockCBUProvider(sample))
    assert res2["cbu"]["status"] == "no_change"
    assert res2["cbu"]["updated"] == 0

    # Failing API preserves existing rates and logs error
    res3 = await sync_all_rates(db, cbu_provider=_FailingCBUProvider())
    assert res3["cbu"]["status"] == "error"
    usd = db.query(ExchangeRate).filter(ExchangeRate.currency_code == "USD").first()
    assert usd is not None and usd.rate == 12800.0
    last_log = db.query(ApiSyncLog).order_by(ApiSyncLog.id.desc()).first()
    assert last_log.status == "error"


@pytest.mark.asyncio
async def test_multi_currency_conversion_with_nominal(db_session):
    db, _ = db_session
    sample = [
        NormalizedRate("USD", "840", "AQSH dollari", "Доллар США", "US Dollar", 1, 12800.0, 0.0, "04.12.2026", "CBU", "cbu"),
        NormalizedRate("EUR", "978", "Yevro", "Евро", "Euro", 1, 13600.0, 0.0, "04.12.2026", "CBU", "cbu"),
        NormalizedRate("JPY", "392", "Yaponiya iyenasi", "Японская иена", "Japan Yen", 10, 850.0, 0.0, "04.12.2026", "CBU", "cbu"),
    ]
    await sync_all_rates(db, cbu_provider=_MockCBUProvider(sample))

    # 100 USD -> UZS = 1,280,000
    c1 = convert_currency(db, 100, "USD", "UZS")
    assert c1["result"] == 1280000.0

    # 100 EUR -> USD = (100 * 13600) / 12800 = 106.25
    c2 = convert_currency(db, 100, "EUR", "USD")
    assert c2["result"] == 106.25

    # 100 JPY (nominal 10 = 850 UZS, so 1 JPY = 85 UZS) -> UZS = 8500
    c3 = convert_currency(db, 100, "JPY", "UZS")
    assert c3["result"] == 8500.0

    with pytest.raises(ValueError):
        convert_currency(db, -5, "USD", "UZS")


def test_init_data_hmac_verification():
    token = "123456:TEST_TOKEN_SECRET"
    init_data = _make_signed_init_data(token, user_id=424242)
    verified = verify_telegram_init_data(init_data, bot_token=token)
    assert verified["user"]["id"] == 424242

    with pytest.raises(ValueError):
        verify_telegram_init_data(init_data + "tampered", bot_token=token)


@pytest.mark.asyncio
async def test_alert_evaluation(db_session):
    db, _ = db_session
    sample = [
        NormalizedRate("USD", "840", "AQSH dollari", "Доллар США", "US Dollar", 1, 12900.0, 50.0, "04.12.2026", "CBU", "cbu"),
    ]
    await sync_all_rates(db, cbu_provider=_MockCBUProvider(sample))
    user = get_or_create_user(db, telegram_id=777111, first_name="Ali")
    alert = Alert(
        user_id=user.id,
        currency_code="USD",
        target_currency="UZS",
        condition="above",
        threshold=12800.0,
        is_active=True,
    )
    db.add(alert)
    db.commit()

    triggered = await evaluate_and_dispatch_alerts(db, bot=None)
    assert alert.id in triggered
    db.refresh(alert)
    assert alert.is_active is False


@pytest.mark.asyncio
async def test_fastapi_endpoints_and_admin_override(db_session, monkeypatch):
    db, _ = db_session
    sample = [
        NormalizedRate("USD", "840", "AQSH dollari", "Доллар США", "US Dollar", 1, 12800.0, 20.0, "04.12.2026", "CBU", "cbu"),
        NormalizedRate("EUR", "978", "Yevro", "Евро", "Euro", 1, 13600.0, -10.0, "04.12.2026", "CBU", "cbu"),
    ]
    await sync_all_rates(db, cbu_provider=_MockCBUProvider(sample))

    test_token = "123456:TEST_BOT_TOKEN"
    settings = get_settings()
    monkeypatch.setattr(settings, "bot_token", test_token)
    monkeypatch.setattr(settings, "admin_api_key", "super-secret-admin")
    monkeypatch.setattr(settings, "admin_ids", [999001])

    app = create_app(enable_lifespan_sync=False)
    app.dependency_overrides[get_db] = lambda: db

    client = TestClient(app)

    assert client.get("/api/health").status_code == 200
    boot = client.get("/api/miniapp/bootstrap")
    assert boot.status_code == 200
    assert len(boot.json()["rates"]) == 2
    assert len(client.get("/api/currencies").json()) >= 3
    assert len(client.get("/api/rates").json()) == 2
    bootstrap = client.get("/api/miniapp/bootstrap")
    assert bootstrap.status_code == 200
    assert len(bootstrap.json()["rates"]) == 2
    assert len(bootstrap.json()["usd_history"]) == 1
    assert client.get("/api/rates/USD").json()["rate"] == 12800.0
    assert client.get("/api/convert?amount=10&from=USD&to=UZS").json()["result"] == 128000.0
    assert len(client.get("/api/history/USD").json()) == 1

    # Unauthenticated favorites/alerts must return 401
    assert client.get("/api/favorites").status_code == 401
    assert client.get("/api/alerts").status_code == 401

    signed = _make_signed_init_data(test_token, user_id=999001)
    headers = {"X-Telegram-Init-Data": signed}

    assert client.post("/api/favorites", json={"currency_code": "USD"}, headers=headers).status_code == 201
    assert client.get("/api/favorites", headers=headers).json()[0]["currency_code"] == "USD"

    alert_resp = client.post(
        "/api/alerts",
        json={"currency_code": "USD", "target_currency": "UZS", "condition": "above", "threshold": 13000},
        headers=headers,
    )
    assert alert_resp.status_code == 201
    assert len(client.get("/api/alerts", headers=headers).json()) == 1

    # Admin override preserves official rate
    assert client.post("/api/admin/override", json={"currency_code": "USD", "enabled": True, "manual_rate": 13100}).status_code == 403
    ov_resp = client.post(
        "/api/admin/override",
        json={"currency_code": "USD", "enabled": True, "manual_rate": 13100, "note": "Test override"},
        headers={"X-Admin-Key": "super-secret-admin"},
    )
    assert ov_resp.status_code == 200
    assert ov_resp.json()["official_rate"] == 12800.0
    assert ov_resp.json()["manual_rate"] == 13100.0

    # Mini App and Admin HTML pages serve 200
    assert client.get("/miniapp/").status_code == 200
    assert client.get("/admin").status_code == 200


def test_bot_keyboards_and_handlers():
    kb = main_menu_keyboard()
    flat_texts = [btn.text for row in kb.keyboard for btn in row]
    assert "🚀 VALYUTA KALKULYATORI" in flat_texts
    assert "⚡ Interaktiv ilova (Xabar ichida)" in flat_texts
    assert "💱 Valyuta konvertori" in flat_texts
    assert "📊 Bugungi kurslar" in flat_texts
    assert len(bot_router.message.handlers) >= 11
    assert len(bot_router.widget_query.handlers) >= 1
    assert len(bot_router.inline_query.handlers) >= 1


@pytest.mark.asyncio
async def test_widget_html_and_public_data(db_session):
    from bot.widget import WIDGET_HTML, build_widget_public_data

    db, _ = db_session
    sample = [
        NormalizedRate("USD", "840", "AQSH dollari", "Доллар США", "US Dollar", 1, 12800.0, 20.0, "04.12.2026", "CBU", "cbu"),
    ]
    await sync_all_rates(db, cbu_provider=_MockCBUProvider(sample))
    payload = json.loads(build_widget_public_data(db))
    assert payload["d"] == "04.12.2026"
    assert payload["r"][0]["c"] == "USD"
    assert "Telegram.Widget" in WIDGET_HTML
