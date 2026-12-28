"""aiogram 3.x handlers for UZCURRENCY Telegram Bot."""
from __future__ import annotations

import html
import json
import math
import re
from typing import List, Set

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQuery,
    InlineQueryResultArticle,
    InputTextMessageContent,
    InputWidgetMessageContent,
    Message,
    WebAppInfo,
    WidgetQuery,
)
from sqlalchemy import desc

from bot.keyboards import (
    alert_menu_keyboard,
    all_currencies_pagination_keyboard,
    currency_picker_keyboard,
    favorites_keyboard,
    main_menu_keyboard,
    settings_keyboard,
    swap_result_keyboard,
)
from bot.widget import WIDGET_HTML, build_widget_public_data
from config import get_settings
from database.models import Alert, Currency, ExchangeRate, Favorite, RateHistory, User
from database.session import SessionLocal
from services.auth_service import is_admin_telegram_id
from services.ai_agent import reply_to_user
from services.currency_service import convert_currency, get_latest_sync_info, get_or_create_user

router = Router()

FEATURED_CODES = ["USD", "EUR", "RUB", "GBP", "KZT", "TRY", "CNY", "AED", "KRW", "CHF"]


class ConvertStates(StatesGroup):
    choosing_from = State()
    choosing_to = State()
    entering_amount = State()


class AlertStates(StatesGroup):
    choosing_condition = State()
    choosing_currency = State()
    entering_threshold = State()


def _ensure_user(message_or_cb_user) -> User | None:
    if not message_or_cb_user:
        return None
    db = SessionLocal()
    try:
        user = get_or_create_user(
            db,
            telegram_id=message_or_cb_user.id,
            username=message_or_cb_user.username,
            first_name=message_or_cb_user.first_name,
            last_name=message_or_cb_user.last_name,
            language_code=message_or_cb_user.language_code or "uz",
        )
        return user
    finally:
        db.close()


def _format_rate_line(rate: ExchangeRate, ccy: Currency) -> str:
    sign = "+" if rate.diff > 0 else ""
    arrow = "🟢 ▲" if rate.diff > 0 else ("🔴 ▼" if rate.diff < 0 else "⚪ •")
    return (
        f"<b>{rate.currency_code}</b> — {ccy.name_uz}\n"
        f"   💰 {rate.nominal} {rate.currency_code} = <b>{rate.rate:,.2f} UZS</b>\n"
        f"   {arrow} {sign}{rate.diff:,.2f} ({sign}{rate.diff_percent:.2f}%) | 📅 {rate.rate_date}"
    )


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    user = _ensure_user(message.from_user)
    if user and user.is_blocked:
        await message.answer("⛔ Sizning hisobingiz administrator tomonidan bloklangan.")
        return

    settings = get_settings()
    name = (
        html.escape(message.from_user.first_name)
        if message.from_user
        else "Foydalanuvchi"
    )
    welcome = (
        f"Assalomu alaykum, <b>{name}</b>! 👋\n\n"
        f"🏦 <b>UZCURRENCY</b> — O'zbekiston Markaziy bankining rasmiy valyuta kurslari, "
        f"ko'p valyutali konvertor va kurs bildirishnomalari platformasiga xush kelibsiz!\n\n"
        f"Quyidagi <b>🚀 VALYUTA KALKULYATORI</b> tugmasi orqali to'liq ilovani Telegram ichida oching "
        f"yoki pastdagi menyudan foydalaning."
    )
    await message.answer(welcome, reply_markup=main_menu_keyboard(), parse_mode="HTML")
    if settings.has_https_mini_app:
        inline_app_kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🚀 UZCURRENCY Ilovasini Ochish",
                        web_app=WebAppInfo(url=settings.mini_app_url),
                    )
                ]
            ]
        )
        await message.answer(
            "🌐 <b>Barcha funksiyalar bitta ilovada:</b> Konvertor, Kurslar, Tarix, Grafiklar, Sevimlilar va Sozlamalar.",
            reply_markup=inline_app_kb,
            parse_mode="HTML",
        )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    text = (
        "📖 <b>UZCURRENCY yordam bo'limi</b>\n\n"
        "Mavjud buyruqlar:\n"
        "/start — Asosiy menyu\n"
        "/rates — Bugungi rasmiy kurslar\n"
        "/convert — Valyuta konvertori\n"
        "/ai — AI valyuta yordamchisi\n"
        "/favorites — Sevimli valyutalar\n"
        "/settings — Shaxsiy sozlamalar\n"
        "/help — Yordam\n\n"
        "🏦 Ma'lumotlar manbasi: O'zbekiston Respublikasi Markaziy banki rasmiy API."
    )
    await message.answer(text, parse_mode="HTML", reply_markup=main_menu_keyboard())


@router.message(F.text == "🚀 VALYUTA KALKULYATORI")
async def open_miniapp_fallback(message: Message) -> None:
    settings = get_settings()
    if settings.has_https_mini_app:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🚀 Mini App'ni ochish",
                        web_app={"url": settings.mini_app_url},
                    )
                ]
            ]
        )
        await message.answer("Telegram Mini App'ni ochish uchun tugmani bosing:", reply_markup=kb)
    else:
        await message.answer(
            "🚀 <b>Telegram Mini App</b>\n\n"
            f"Mini App lokal serverda ishlamoqda: <code>http://localhost:{settings.api_port}/miniapp/</code>\n"
            "Telegram ichida tugma orqali ochish uchun <code>.env</code> faylida HTTPS manzilni "
            "(<code>MINI_APP_URL=https://...</code>) ko'rsating.",
            parse_mode="HTML",
        )


@router.message(Command("rates"))
@router.message(F.text == "📊 Bugungi kurslar")
async def show_today_rates(message: Message) -> None:
    user = _ensure_user(message.from_user)
    if user and user.is_blocked:
        return

    db = SessionLocal()
    try:
        rows = (
            db.query(ExchangeRate, Currency)
            .join(Currency, ExchangeRate.currency_code == Currency.code)
            .filter(ExchangeRate.currency_code.in_(FEATURED_CODES))
            .all()
        )
        order_map = {code: idx for idx, code in enumerate(FEATURED_CODES)}
        rows.sort(key=lambda pair: order_map.get(pair[0].currency_code, 999))
        last_sync = get_latest_sync_info(db)

        if not rows:
            await message.answer("⚠️ Kurslar hali yuklanmagan. Birozdan so'ng qayta urinib ko'ring.")
            return

        lines = ["📊 <b>Bugungi rasmiy valyuta kurslari</b>\n"]
        for rate, ccy in rows:
            lines.append(_format_rate_line(rate, ccy))

        sync_str = last_sync.synced_at.strftime("%d.%m.%Y %H:%M UTC") if last_sync else "-"
        lines.append(
            f"\n🏦 Manba: O'zbekiston Markaziy banki\n"
            f"🕒 Oxirgi tekshiruv: {sync_str}"
        )
        await message.answer("\n\n".join(lines), parse_mode="HTML")
    finally:
        db.close()


@router.message(Command("convert"))
@router.message(F.text == "💱 Valyuta konvertori")
async def start_converter(message: Message, state: FSMContext) -> None:
    user = _ensure_user(message.from_user)
    if user and user.is_blocked:
        return

    await state.set_state(ConvertStates.choosing_from)
    await message.answer(
        "💱 <b>Valyuta konvertori</b>\n\n1-qadam: <b>Manba valyutani</b> tanlang (yoki kodini yozing, masalan <code>USD</code>):",
        reply_markup=currency_picker_keyboard("conv_from"),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "conv_restart")
async def cb_conv_restart(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ConvertStates.choosing_from)
    await callback.message.answer(
        "💱 <b>Yangi hisoblash</b>\n\n1-qadam: <b>Manba valyutani</b> tanlang:",
        reply_markup=currency_picker_keyboard("conv_from"),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(ConvertStates.choosing_from, F.data.startswith("conv_from:"))
async def cb_conv_from(callback: CallbackQuery, state: FSMContext) -> None:
    code = callback.data.split(":", 1)[1]
    await state.update_data(from_code=code)
    await state.set_state(ConvertStates.choosing_to)
    await callback.message.edit_text(
        f"✅ Manba valyuta: <b>{code}</b>\n\n2-qadam: <b>Maqsad valyutani</b> tanlang:",
        reply_markup=currency_picker_keyboard("conv_to"),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(ConvertStates.choosing_from)
async def msg_conv_from(message: Message, state: FSMContext) -> None:
    code = (message.text or "").strip().upper()
    db = SessionLocal()
    try:
        exists = db.query(Currency).filter(Currency.code == code).first()
    finally:
        db.close()
    if not exists:
        await message.answer("❌ Bunday valyuta kodi topilmadi. Masalan: USD, EUR, UZS")
        return
    await state.update_data(from_code=code)
    await state.set_state(ConvertStates.choosing_to)
    await message.answer(
        f"✅ Manba valyuta: <b>{code}</b>\n\n2-qadam: <b>Maqsad valyutani</b> tanlang (yoki kodini yozing):",
        reply_markup=currency_picker_keyboard("conv_to"),
        parse_mode="HTML",
    )


@router.callback_query(ConvertStates.choosing_to, F.data.startswith("conv_to:"))
async def cb_conv_to(callback: CallbackQuery, state: FSMContext) -> None:
    code = callback.data.split(":", 1)[1]
    await state.update_data(to_code=code)
    await state.set_state(ConvertStates.entering_amount)
    data = await state.get_data()
    await callback.message.edit_text(
        f"💱 <b>{data['from_code']} → {code}</b>\n\n3-qadam: Konvertatsiya qilinadigan <b>summani</b> kiriting (masalan: <code>100</code>):",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(ConvertStates.choosing_to)
async def msg_conv_to(message: Message, state: FSMContext) -> None:
    code = (message.text or "").strip().upper()
    db = SessionLocal()
    try:
        exists = db.query(Currency).filter(Currency.code == code).first()
    finally:
        db.close()
    if not exists:
        await message.answer("❌ Bunday valyuta kodi topilmadi. Masalan: UZS, USD, EUR")
        return
    await state.update_data(to_code=code)
    await state.set_state(ConvertStates.entering_amount)
    data = await state.get_data()
    await message.answer(
        f"💱 <b>{data['from_code']} → {code}</b>\n\n3-qadam: <b>Summani</b> kiriting:",
        parse_mode="HTML",
    )


@router.message(ConvertStates.entering_amount)
async def msg_conv_amount(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").replace(" ", "").replace(",", ".")
    try:
        amount = float(raw)
        if amount < 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Iltimos, musbat raqam kiriting. Masalan: <code>100</code>", parse_mode="HTML")
        return

    data = await state.get_data()
    from_code = data.get("from_code", "USD")
    to_code = data.get("to_code", "UZS")

    db = SessionLocal()
    try:
        res = convert_currency(db, amount=amount, from_code=from_code, to_code=to_code)
    except Exception as exc:
        await message.answer(f"❌ Xatolik: {exc}")
        return
    finally:
        db.close()

    await state.clear()
    text = (
        f"💱 <b>Konvertatsiya natijasi</b>\n\n"
        f"<b>{amount:,.2f} {from_code} = {res['result']:,.2f} {to_code}</b>\n\n"
        f"📐 1 {from_code} = {res['unit_rate']:,.4f} {to_code}\n"
        f"📅 Kurs sanasi: {res['from_rate_date']}\n"
        f"🏦 Manba: {res['from_source']}"
    )
    await message.answer(
        text,
        reply_markup=swap_result_keyboard(from_code, to_code, amount),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("swap:"))
async def cb_swap_conversion(callback: CallbackQuery) -> None:
    _, from_code, to_code, amount_str = callback.data.split(":", 3)
    amount = float(amount_str)
    db = SessionLocal()
    try:
        res = convert_currency(db, amount=amount, from_code=from_code, to_code=to_code)
    finally:
        db.close()

    text = (
        f"💱 <b>Teskari konvertatsiya natijasi</b>\n\n"
        f"<b>{amount:,.2f} {from_code} = {res['result']:,.2f} {to_code}</b>\n\n"
        f"📐 1 {from_code} = {res['unit_rate']:,.4f} {to_code}\n"
        f"📅 Kurs sanasi: {res['from_rate_date']}\n"
        f"🏦 Manba: {res['from_source']}"
    )
    await callback.message.edit_text(
        text,
        reply_markup=swap_result_keyboard(from_code, to_code, amount),
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(F.text == "📈 Kurslar grafigi")
async def show_charts(message: Message) -> None:
    await message.answer(
        "📈 <b>Kurslar grafigi</b>\n\nQaysi valyuta dinamikasini ko'rmoqchisiz?",
        reply_markup=currency_picker_keyboard("chart_ccy", ["USD", "EUR", "RUB", "GBP", "KZT", "TRY", "CNY", "AED"]),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("chart_ccy:"))
async def cb_chart_ccy(callback: CallbackQuery) -> None:
    code = callback.data.split(":", 1)[1]
    db = SessionLocal()
    try:
        points = (
            db.query(RateHistory)
            .filter(RateHistory.currency_code == code)
            .order_by(desc(RateHistory.recorded_at))
            .limit(10)
            .all()
        )
    finally:
        db.close()

    if not points:
        await callback.message.answer(f"📉 {code} uchun tarixiy ma'lumot hali yetarli emas.")
        await callback.answer()
        return

    points = list(reversed(points))
    rates = [p.rate for p in points]
    min_r, max_r = min(rates), max(rates)
    blocks = "▁▂▃▄▅▆▇█"
    spark = ""
    for r in rates:
        if max_r == min_r:
            spark += blocks[3]
        else:
            idx = int(((r - min_r) / (max_r - min_r)) * (len(blocks) - 1))
            spark += blocks[idx]

    lines = [f"📈 <b>{code} — So'nggi {len(points)} ta qayd etilgan kurs</b>\n", f"Grafik: <code>{spark}</code>\n"]
    for p in points[-5:]:
        lines.append(f"• {p.rate_date}: <b>{p.rate:,.2f} UZS</b>")
    await callback.message.answer("\n".join(lines), parse_mode="HTML")
    await callback.answer()


@router.message(Command("favorites"))
@router.message(F.text == "⭐ Sevimli valyutalar")
async def show_favorites(message: Message) -> None:
    user = _ensure_user(message.from_user)
    if not user or user.is_blocked:
        return

    db = SessionLocal()
    try:
        favs = db.query(Favorite).filter(Favorite.user_id == user.id).all()
        fav_codes: Set[str] = {f.currency_code for f in favs}
        all_ccy = [c.code for c in db.query(Currency).filter(Currency.code != "UZS").order_by(Currency.code).all()]

        if fav_codes:
            rows = (
                db.query(ExchangeRate, Currency)
                .join(Currency, ExchangeRate.currency_code == Currency.code)
                .filter(ExchangeRate.currency_code.in_(fav_codes))
                .all()
            )
            text = "⭐ <b>Sevimli valyutalaringiz:</b>\n\n" + "\n\n".join(
                _format_rate_line(r, c) for r, c in rows
            )
        else:
            text = "⭐ Sizda hali sevimli valyutalar yo'q. Quyidan tanlang:"

        await message.answer(
            text + "\n\nQo'shish/o'chirish uchun valyutani bosing:",
            reply_markup=favorites_keyboard(all_ccy or FEATURED_CODES, fav_codes),
            parse_mode="HTML",
        )
    finally:
        db.close()


@router.callback_query(F.data.startswith("fav_toggle:"))
async def cb_fav_toggle(callback: CallbackQuery) -> None:
    user = _ensure_user(callback.from_user)
    if not user:
        return
    code = callback.data.split(":", 1)[1]

    db = SessionLocal()
    try:
        existing = (
            db.query(Favorite)
            .filter(Favorite.user_id == user.id, Favorite.currency_code == code)
            .first()
        )
        if existing:
            db.delete(existing)
            msg = f"☆ {code} sevimlilardan olib tashlandi"
        else:
            db.add(Favorite(user_id=user.id, currency_code=code))
            msg = f"⭐ {code} sevimlilarga qo'shildi"
        db.commit()

        favs = db.query(Favorite).filter(Favorite.user_id == user.id).all()
        fav_codes: Set[str] = {f.currency_code for f in favs}
        all_ccy = [c.code for c in db.query(Currency).filter(Currency.code != "UZS").order_by(Currency.code).all()]

        await callback.message.edit_reply_markup(
            reply_markup=favorites_keyboard(all_ccy or FEATURED_CODES, fav_codes)
        )
        await callback.answer(msg)
    finally:
        db.close()


@router.message(F.text == "🔔 Kurs bildirishnomalari")
async def show_alerts_menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "🔔 <b>Kurs bildirishnomalari</b>\n\n"
        "Valyuta kursi siz belgilagan chegaradan oshganda yoki pasayganda bot avtomatik xabar yuboradi.",
        reply_markup=alert_menu_keyboard(),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("alert_cond:"))
async def cb_alert_cond(callback: CallbackQuery, state: FSMContext) -> None:
    cond = callback.data.split(":", 1)[1]
    await state.update_data(condition=cond)
    await state.set_state(AlertStates.choosing_currency)
    cond_label = "oshsa" if cond == "above" else "pasaysa"
    await callback.message.answer(
        f"🔔 Shart: kurs belgilangan qiymatdan <b>{cond_label}</b>.\n\nQaysi valyutani kuzatamiz?",
        reply_markup=currency_picker_keyboard("alert_ccy", ["USD", "EUR", "RUB", "GBP", "KZT", "TRY", "CNY", "AED"]),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(AlertStates.choosing_currency, F.data.startswith("alert_ccy:"))
async def cb_alert_ccy(callback: CallbackQuery, state: FSMContext) -> None:
    code = callback.data.split(":", 1)[1]
    await state.update_data(currency_code=code)
    await state.set_state(AlertStates.entering_threshold)
    await callback.message.answer(
        f"1 <b>{code}</b> uchun UZS chegarasini kiriting (masalan: <code>12500</code>):",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(AlertStates.entering_threshold)
async def msg_alert_threshold(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").replace(" ", "").replace(",", ".")
    try:
        threshold = float(raw)
        if threshold <= 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Iltimos, musbat raqam kiriting (masalan: 12500)")
        return

    user = _ensure_user(message.from_user)
    if not user:
        return
    data = await state.get_data()
    code = data["currency_code"]
    cond = data["condition"]

    db = SessionLocal()
    try:
        db.add(
            Alert(
                user_id=user.id,
                currency_code=code,
                target_currency="UZS",
                condition=cond,
                threshold=threshold,
                is_active=True,
            )
        )
        db.commit()
    finally:
        db.close()

    await state.clear()
    cond_text = "dan oshsa" if cond == "above" else "dan pastlasa"
    await message.answer(
        f"✅ Bildirishnoma saqlandi!\n1 {code} = <b>{threshold:,.2f} UZS</b> {cond_text} sizga xabar yuboraman.",
        parse_mode="HTML",
    )


@router.callback_query(F.data == "alert_list")
async def cb_alert_list(callback: CallbackQuery) -> None:
    user = _ensure_user(callback.from_user)
    if not user:
        return
    db = SessionLocal()
    try:
        alerts = (
            db.query(Alert)
            .filter(Alert.user_id == user.id)
            .order_by(desc(Alert.created_at))
            .limit(15)
            .all()
        )
    finally:
        db.close()

    if not alerts:
        await callback.message.answer("📋 Sizda hali bildirishnomalar yo'q.")
    else:
        lines = ["📋 <b>Sizning bildirishnomalaringiz:</b>\n"]
        for a in alerts:
            st = "🟢 Faol" if a.is_active else "✅ Yuborilgan"
            cond = "≥" if a.condition == "above" else "≤"
            lines.append(f"• #{a.id} | 1 {a.currency_code} {cond} {a.threshold:,.2f} {a.target_currency} — {st}")
        await callback.message.answer("\n".join(lines), parse_mode="HTML")
    await callback.answer()


@router.message(F.text == "🌍 Barcha valyutalar")
async def show_all_currencies(message: Message) -> None:
    await _send_all_currencies_page(message, page=0, edit=False)


@router.callback_query(F.data.startswith("all_page:"))
async def cb_all_page(callback: CallbackQuery) -> None:
    page = int(callback.data.split(":", 1)[1])
    await _send_all_currencies_page(callback.message, page=page, edit=True)
    await callback.answer()


async def _send_all_currencies_page(message: Message, page: int, edit: bool) -> None:
    per_page = 12
    db = SessionLocal()
    try:
        rows = (
            db.query(ExchangeRate, Currency)
            .join(Currency, ExchangeRate.currency_code == Currency.code)
            .filter(ExchangeRate.currency_code != "UZS")
            .order_by(ExchangeRate.currency_code.asc())
            .all()
        )
    finally:
        db.close()

    if not rows:
        await message.answer("⚠️ Valyutalar ro'yxati bo'sh.")
        return

    total_pages = max(1, math.ceil(len(rows) / per_page))
    page = max(0, min(page, total_pages - 1))
    chunk = rows[page * per_page : (page + 1) * per_page]

    lines = [f"🌍 <b>Barcha valyutalar ({len(rows)} ta) — Sahifa {page + 1}/{total_pages}</b>\n"]
    for rate, ccy in chunk:
        sign = "+" if rate.diff > 0 else ""
        lines.append(
            f"• <b>{rate.currency_code}</b> ({ccy.name_uz}): {rate.rate:,.2f} UZS ({sign}{rate.diff:,.2f})"
        )

    kb = all_currencies_pagination_keyboard(page, total_pages)
    text = "\n".join(lines)
    if edit:
        await message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    else:
        await message.answer(text, reply_markup=kb, parse_mode="HTML")


@router.message(Command("settings"))
async def cmd_settings(message: Message) -> None:
    user = _ensure_user(message.from_user)
    if not user:
        return
    await message.answer(
        f"⚙️ <b>Sozlamalar</b>\n\nAsosiy valyuta: <b>{user.default_currency}</b>\nO'zgartirish uchun tanlang:",
        reply_markup=settings_keyboard(user.default_currency),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("set_def_ccy:"))
async def cb_set_def_ccy(callback: CallbackQuery) -> None:
    code = callback.data.split(":", 1)[1]
    user = _ensure_user(callback.from_user)
    if not user:
        return
    db = SessionLocal()
    try:
        db_user = db.query(User).filter(User.id == user.id).first()
        if db_user:
            db_user.default_currency = code
            db.commit()
    finally:
        db.close()
    await callback.message.edit_reply_markup(reply_markup=settings_keyboard(code))
    await callback.answer(f"Asosiy valyuta {code} ga o'zgartirildi")


@router.message(F.text == "ℹ️ Ma'lumot")
async def show_info(message: Message) -> None:
    db = SessionLocal()
    try:
        last_sync = get_latest_sync_info(db)
        total_ccy = db.query(Currency).filter(Currency.code != "UZS").count()
    finally:
        db.close()

    sync_str = last_sync.synced_at.strftime("%d.%m.%Y %H:%M UTC") if last_sync else "-"
    text = (
        "ℹ️ <b>UZCURRENCY haqida</b>\n\n"
        "Bu platforma O'zbekiston Respublikasi Markaziy bankining rasmiy valyuta kurslari "
        "asosida ishlaydi.\n\n"
        f"🏦 Manba: <code>cbu.uz</code> rasmiy JSON API\n"
        f"🌍 Qo'llab-quvvatlanadigan valyutalar: <b>{total_ccy}</b> ta\n"
        f"🕒 Oxirgi sinxronizatsiya: {sync_str}\n\n"
        "📌 Eslatma: Rasmiy kurslar dam olish va bayram kunlari oxirgi e'lon qilingan "
        "rasmiy kurs bo'yicha saqlanadi."
    )
    await message.answer(text, parse_mode="HTML")


@router.message(Command("admin"))
async def cmd_admin(message: Message) -> None:
    if not message.from_user or not is_admin_telegram_id(message.from_user.id):
        await message.answer("⛔ Sizda admin ruxsati yo'q.")
        return

    db = SessionLocal()
    try:
        total_users = db.query(User).count()
        active_alerts = db.query(Alert).filter(Alert.is_active.is_(True)).count()
        total_ccy = db.query(Currency).count()
        last_sync = get_latest_sync_info(db)
    finally:
        db.close()

    settings = get_settings()
    text = (
        "🛡️ <b>UZCURRENCY Admin Panel</b>\n\n"
        f"👥 Foydalanuvchilar: <b>{total_users}</b>\n"
        f"🔔 Faol bildirishnomalar: <b>{active_alerts}</b>\n"
        f"💱 Valyutalar soni: <b>{total_ccy}</b>\n"
        f"🔄 Oxirgi sync: {last_sync.status if last_sync else '-'}\n"
        f"🌐 Web Admin: <code>http://localhost:{settings.api_port}/admin</code>"
    )
    await message.answer(text, parse_mode="HTML")


@router.message(Command("widget"))
@router.message(F.text == "⚡ Interaktiv ilova (Xabar ichida)")
async def send_interactive_widget(message: Message) -> None:
    user = _ensure_user(message.from_user)
    if user and user.is_blocked:
        return

    db = SessionLocal()
    try:
        public_data = build_widget_public_data(db)
    finally:
        db.close()

    try:
        await message.bot.send_widget(
            chat_id=message.chat.id,
            html=WIDGET_HTML,
            width=360,
            height=340,
            public_data=public_data,
            allow_queries=True,
            caption="⚡ <b>UZCURRENCY Interaktiv Xabar Ilovasi</b> — Konvertor, Kurslar, Grafik va Bildirishnomalar",
            parse_mode="HTML",
        )
    except Exception:
        # Fallback for clients/servers that don't yet support send_widget
        await show_today_rates(message)


@router.widget_query()
async def handle_widget_query(query: WidgetQuery) -> None:
    user = _ensure_user(query.from_user)
    if not user or user.is_blocked:
        await query.bot.answer_widget_query(widget_query_id=query.id, data="Ruxsat yo'q")
        return

    raw_data = query.data.data if query.data and hasattr(query.data, "data") else "{}"
    try:
        payload = json.loads(raw_data)
    except Exception:
        await query.bot.answer_widget_query(widget_query_id=query.id, data="Noto'g'ri so'rov")
        return

    act = payload.get("act")
    code = str(payload.get("c", "USD")).strip().upper()
    db = SessionLocal()
    try:
        if act == "fav":
            existing = (
                db.query(Favorite)
                .filter(Favorite.user_id == user.id, Favorite.currency_code == code)
                .first()
            )
            if existing:
                db.delete(existing)
                msg = f"☆ {code} sevimlilardan o'chirildi"
            else:
                db.add(Favorite(user_id=user.id, currency_code=code))
                msg = f"⭐ {code} sevimlilarga qo'shildi"
            db.commit()
            await query.bot.answer_widget_query(widget_query_id=query.id, data=msg)
            return

        if act == "alert":
            cond = payload.get("cond", "above")
            if cond not in ("above", "below"):
                cond = "above"
            th = float(payload.get("th", 0))
            if th <= 0:
                await query.bot.answer_widget_query(widget_query_id=query.id, data="Musbat qiymat kiriting")
                return
            db.add(
                Alert(
                    user_id=user.id,
                    currency_code=code,
                    target_currency="UZS",
                    condition=cond,
                    threshold=th,
                    is_active=True,
                )
            )
            db.commit()
            await query.bot.answer_widget_query(
                widget_query_id=query.id,
                data=f"🔔 1 {code} {'≥' if cond == 'above' else '≤'} {th:,.0f} UZS saqlandi!",
            )
            return
    finally:
        db.close()

    await query.bot.answer_widget_query(widget_query_id=query.id, data="OK")


@router.inline_query()
async def handle_inline_query(inline_query: InlineQuery) -> None:
    q = (inline_query.query or "").strip()
    db = SessionLocal()
    try:
        public_data = build_widget_public_data(db)
        results = [
            InlineQueryResultArticle(
                id="uzcurrency_widget",
                title="⚡ UZCURRENCY Interaktiv Xabar Ilovasi",
                description="Konvertor, barcha kurslar, grafik va bildirishnomalar xabar ichida",
                input_message_content=InputWidgetMessageContent(
                    html=WIDGET_HTML,
                    width=360,
                    height=340,
                    public_data=public_data,
                    allow_queries=True,
                    caption="⚡ <b>UZCURRENCY</b> — Jonli valyuta ilovasi",
                    parse_mode="HTML",
                ),
            )
        ]

        # Parse quick conversion like "100 USD" or "50 EUR UZS"
        m = re.match(r"^\s*([0-9]+(?:[.,][0-9]+)?)\s+([A-Za-z]{3})(?:\s+([A-Za-z]{3}))?\s*$", q)
        if m:
            amount = float(m.group(1).replace(",", "."))
            src = m.group(2).upper()
            dst = (m.group(3) or "UZS").upper()
            try:
                conv = convert_currency(db, amount=amount, from_code=src, to_code=dst)
                results.insert(
                    0,
                    InlineQueryResultArticle(
                        id=f"conv_{src}_{dst}",
                        title=f"💱 {amount:,.2f} {src} = {conv['result']:,.2f} {dst}",
                        description=f"1 {src} = {conv['unit_rate']:,.4f} {dst} (CBU: {conv['from_rate_date']})",
                        input_message_content=InputTextMessageContent(
                            message_text=(
                                f"💱 <b>{amount:,.2f} {src} = {conv['result']:,.2f} {dst}</b>\n"
                                f"📐 1 {src} = {conv['unit_rate']:,.4f} {dst}\n"
                                f"📅 Sana: {conv['from_rate_date']} | 🏦 {conv['from_source']}"
                            ),
                            parse_mode="HTML",
                        ),
                    ),
                )
            except Exception:
                pass

        await inline_query.answer(results, cache_time=60, is_personal=False)
    finally:
        db.close()


@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.message(Command("ai"))
@router.message(F.text == "🤖 AI yordamchi")
async def open_ai_helper(message: Message, state: FSMContext) -> None:
    await state.clear()
    settings = get_settings()
    status = (
        "✅ Gemini AI tayyor. Savolingizni oddiy tilda yuboring."
        if settings.gemini_api_key
        else "⚠️ Gemini kaliti sozlanmagan. Google AI Studio'dan kalit olib <code>.env</code> faylidagi <code>GEMINI_API_KEY</code> ga yozing."
    )
    await message.answer(
        "🤖 <b>Gemini AI valyuta yordamchisi</b>\n\n"
        "Savolingizni oddiy tilda yozing. Masalan: <code>100 dollar qancha?</code>, "
        "<code>nechta valyuta bor?</code> yoki <code>100 000 so'mni dirhamga aylantir</code>.\n\n"
        f"{status}",
        parse_mode="HTML",
    )


@router.message(F.text)
async def conversational_currency_agent(message: Message) -> None:
    user = _ensure_user(message.from_user)
    if user and user.is_blocked:
        return

    db = SessionLocal()
    try:
        answer = await reply_to_user(
            db,
            message.text or "",
            user_id=message.from_user.id if message.from_user else None,
        )
    finally:
        db.close()
    await message.answer(answer, parse_mode="HTML")
