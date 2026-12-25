"""Reply and inline keyboards for the UZCURRENCY Telegram Bot."""
from __future__ import annotations

from typing import List, Set

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

from config import get_settings

POPULAR_CODES = ["UZS", "USD", "EUR", "RUB", "GBP", "KZT", "TRY", "CNY", "AED", "KRW"]


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    settings = get_settings()
    rows: List[List[KeyboardButton]] = []

    if settings.has_https_mini_app:
        rows.append([
            KeyboardButton(
                text="🚀 VALYUTA KALKULYATORI",
                web_app=WebAppInfo(url=settings.mini_app_url),
            )
        ])
    else:
        rows.append([KeyboardButton(text="🚀 VALYUTA KALKULYATORI")])

    rows.extend([
        [KeyboardButton(text="🤖 AI yordamchi")],
        [KeyboardButton(text="⚡ Interaktiv ilova (Xabar ichida)")],
        [
            KeyboardButton(text="💱 Valyuta konvertori"),
            KeyboardButton(text="📊 Bugungi kurslar"),
        ],
        [
            KeyboardButton(text="📈 Kurslar grafigi"),
            KeyboardButton(text="⭐ Sevimli valyutalar"),
        ],
        [
            KeyboardButton(text="🔔 Kurs bildirishnomalari"),
            KeyboardButton(text="🌍 Barcha valyutalar"),
        ],
        [KeyboardButton(text="ℹ️ Ma'lumot")],
    ])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def currency_picker_keyboard(prefix: str, codes: List[str] | None = None) -> InlineKeyboardMarkup:
    items = codes or POPULAR_CODES
    buttons: List[List[InlineKeyboardButton]] = []
    row: List[InlineKeyboardButton] = []
    for code in items:
        row.append(InlineKeyboardButton(text=code, callback_data=f"{prefix}:{code}"))
        if len(row) == 4:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def swap_result_keyboard(from_code: str, to_code: str, amount: float) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"🔄 Teskari almashtirish ({to_code} → {from_code})",
                    callback_data=f"swap:{to_code}:{from_code}:{amount}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="💱 Yangi hisoblash",
                    callback_data="conv_restart",
                )
            ],
        ]
    )


def favorites_keyboard(all_codes: List[str], user_favs: Set[str]) -> InlineKeyboardMarkup:
    buttons: List[List[InlineKeyboardButton]] = []
    row: List[InlineKeyboardButton] = []
    for code in all_codes[:20]:
        mark = "⭐" if code in user_favs else "☆"
        row.append(InlineKeyboardButton(text=f"{mark} {code}", callback_data=f"fav_toggle:{code}"))
        if len(row) == 3:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def all_currencies_pagination_keyboard(page: int, total_pages: int) -> InlineKeyboardMarkup:
    nav: List[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="⬅️ Oldingi", callback_data=f"all_page:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="noop"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton(text="Keyingi ➡️", callback_data=f"all_page:{page + 1}"))
    return InlineKeyboardMarkup(inline_keyboard=[nav])


def alert_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📈 Oshsa xabar ber", callback_data="alert_cond:above"),
                InlineKeyboardButton(text="📉 Pasaysa xabar ber", callback_data="alert_cond:below"),
            ],
            [InlineKeyboardButton(text="📋 Mening bildirishnomalarim", callback_data="alert_list")],
        ]
    )


def settings_keyboard(current_default: str) -> InlineKeyboardMarkup:
    row = [
        InlineKeyboardButton(
            text=f"{'✅ ' if current_default == c else ''}{c}",
            callback_data=f"set_def_ccy:{c}",
        )
        for c in ["USD", "EUR", "RUB", "UZS"]
    ]
    return InlineKeyboardMarkup(inline_keyboard=[row])
