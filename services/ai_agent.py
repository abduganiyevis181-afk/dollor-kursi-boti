"""Conversational currency helper with exact conversions from the local rate database."""
from __future__ import annotations

import re
import unicodedata
from typing import Any

import httpx
from sqlalchemy.orm import Session

from config import get_settings
from database.models import Currency, ExchangeRate
from services.currency_service import convert_currency


_ALIASES: dict[str, tuple[str, ...]] = {
    "USD": ("usd", "dollar", "dollor", "dollari", "aqsh dollari", "американский доллар", "доллар"),
    "UZS": ("uzs", "som", "so'm", "sum", "soum", "uzbek som", "узбекский сум", "сум"),
    "EUR": ("eur", "euro", "yevro", "евро"),
    "RUB": ("rub", "rubl", "rublь", "ruble", "рубль", "рублей"),
    "GBP": ("gbp", "funt", "britan funti", "фунт"),
    "KZT": ("kzt", "tenge", "тенге"),
    "TRY": ("try", "turk lirasi", "lira", "лира"),
    "CNY": ("cny", "yuan", "yuан", "юань"),
    "AED": ("aed", "dirham", "dirham", "дирхам"),
    "KRW": ("krw", "von", "won", "вона"),
    "CHF": ("chf", "shveytsariya franki", "frank", "франк"),
    "JPY": ("jpy", "yen", "iyena", "иена"),
    "CAD": ("cad", "kanada dollari", "канадский доллар"),
    "AUD": ("aud", "avstraliya dollari", "австралийский доллар"),
    "INR": ("inr", "hind rupiyasi", "рупия"),
}

_NUMBER_RE = re.compile(
    r"(?<!\w)(\d{1,3}(?:[ \u00a0]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)(?!\w)"
)


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    value = value.replace("ʻ", "'").replace("ʼ", "'").replace("’", "'").replace("‘", "'")
    value = value.replace("'", "")
    return re.sub(r"[^\w\s]", " ", value, flags=re.UNICODE).strip()


def _currency_mentions(text: str, db: Session) -> list[tuple[int, int, str]]:
    normalized = _normalize(text)
    aliases: dict[str, set[str]] = {code: set(values) for code, values in _ALIASES.items()}
    for currency in db.query(Currency.code, Currency.name_uz, Currency.name_en, Currency.name_ru).all():
        code, name_uz, name_en, name_ru = currency
        aliases.setdefault(code.upper(), set()).add(code.lower())
        for name in (name_uz, name_en, name_ru):
            if name:
                aliases[code.upper()].add(name)

    matches: list[tuple[int, int, str]] = []
    for code, words in aliases.items():
        for word in words:
            alias = _normalize(word)
            if not alias:
                continue
            pattern = r"(?<!\w)" + re.escape(alias) + r"(?:\w*)?(?!\w)"
            for found in re.finditer(pattern, normalized, flags=re.UNICODE):
                matches.append((found.start(), found.end(), code))

    # Prefer the longest name at a position (e.g. "AQSH dollari" over "dollar").
    matches.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    unique: list[tuple[int, int, str]] = []
    for match in matches:
        if any(match[0] < old[1] and old[0] < match[1] for old in unique):
            continue
        unique.append(match)
    return sorted(unique)


def _parse_amount(text: str) -> float | None:
    match = _NUMBER_RE.search(text)
    if not match:
        return None
    raw = match.group(1).replace(" ", "").replace("\u00a0", "")
    if "," in raw and "." in raw:
        raw = raw.replace(",", "") if raw.rfind(".") > raw.rfind(",") else raw.replace(".", "").replace(",", ".")
    else:
        raw = raw.replace(",", ".")
    try:
        amount = float(raw)
    except ValueError:
        return None
    return amount if amount > 0 else None


def _is_conversion_request(text: str, amount: float | None, mentions: list[tuple[int, int, str]]) -> bool:
    if amount is None:
        return False
    normalized = _normalize(text)
    intent_words = (
        "qancha", "necha", "boladi", "chiqadi", "hisobla", "hisoblab", "konvert",
        "almashtir", "much", "worth", "сколько", "будет", "стоит",
    )
    has_conversion_intent = any(
        re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", normalized, flags=re.UNICODE)
        for word in intent_words
    )
    return bool(mentions) and (has_conversion_intent or len({item[2] for item in mentions}) >= 2)


def _format_conversion(db: Session, amount: float, source: str, target: str) -> str:
    result = convert_currency(db, amount=amount, from_code=source, to_code=target)
    date = result["from_rate_date"]
    text = (
        f"💱 <b>{amount:,.2f} {source} = {result['result']:,.2f} {target}</b>\n\n"
        f"📐 1 {source} = {result['unit_rate']:,.4f} {target}\n"
        f"📅 Kurs sanasi: {date}\n"
        f"🏦 Manba: {result['from_source']}"
    )
    return text


def _rate_answer(db: Session, code: str) -> str:
    result = convert_currency(db, amount=1, from_code=code, to_code="UZS")
    return (
        f"📊 <b>Joriy rasmiy kurs</b>\n\n"
        f"1 {code} = <b>{result['result']:,.2f} UZS</b>\n"
        f"📅 Kurs sanasi: {result['from_rate_date']}\n"
        f"🏦 Manba: {result['from_source']}\n\n"
        "Hisoblash uchun masalan <code>100 dollar qancha?</code> deb yozing."
    )


def _recent_rates_context(db: Session) -> str:
    rows = (
        db.query(ExchangeRate)
        .filter(ExchangeRate.currency_code.in_(["USD", "EUR", "RUB", "GBP", "KZT", "TRY", "CNY", "AED"]))
        .all()
    )
    rows.sort(key=lambda row: row.currency_code)
    return "; ".join(
        f"1 {row.currency_code} = {row.rate / row.nominal:,.2f} UZS (sana {row.rate_date}, manba {row.source})"
        for row in rows if row.nominal
    )


async def _ask_openai(db: Session, user_text: str) -> str | None:
    settings = get_settings()
    if not settings.openai_api_key:
        return None
    context = _recent_rates_context(db)
    payload: dict[str, Any] = {
        "model": settings.ai_model,
        "instructions": (
            "Siz UZCURRENCY Telegram botining o'zbek tilida javob beradigan valyuta yordamchisisiz. "
            "Qisqa, aniq va muloyim javob bering. Botning konvertor, kurs, grafik, sevimlilar va kurs ogohlantirishlari bor. "
            "Kurs bo'yicha faqat berilgan ma'lumotdan foydalaning; kelajak kursini aniq deb ko'rsatmang. "
            "Aniq hisob uchun foydalanuvchidan summa va valyutalarni so'rang. HTML teglar ishlatmang. "
            f"Bazadagi so'nggi kurslar: {context or 'hozircha ma’lumot yo‘q'}."
        ),
        "input": user_text[:1500],
        "max_output_tokens": 350,
    }
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(12.0, connect=4.0)) as client:
            response = await client.post(
                settings.ai_api_base_url.rstrip("/") + "/responses",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json=payload,
            )
            response.raise_for_status()
            body = response.json()
            if not isinstance(body, dict):
                return None
            chunks = [
                part["text"]
                for item in body.get("output", [])
                if isinstance(item, dict)
                if item.get("type") == "message"
                for part in item.get("content", [])
                if isinstance(part, dict)
                if part.get("type") == "output_text" and isinstance(part.get("text"), str)
            ]
            content = "\n".join(chunks).strip()
            return content[:3500] if content else None
    except (httpx.HTTPError, AttributeError, KeyError, IndexError, TypeError, ValueError):
        return None


async def reply_to_user(db: Session, text: str) -> str:
    """Return an HTML-safe, rate-grounded response to a free-form Telegram message."""
    mentions = _currency_mentions(text, db)
    amount = _parse_amount(text)

    if _is_conversion_request(text, amount, mentions):
        codes = []
        for _, _, code in mentions:
            if code not in codes:
                codes.append(code)
        if len(codes) >= 2:
            source, target = codes[0], codes[1]
        elif codes[0] == "UZS":
            return "Qaysi valyutaga aylantiray? Masalan: <code>100 000 so'm dollar qancha?</code>"
        else:
            source, target = codes[0], "UZS"
        try:
            return _format_conversion(db, amount, source, target)
        except (LookupError, ValueError) as exc:
            return f"Kechirasiz, {source} yoki {target} uchun kurs topilmadi. <code>/rates</code> orqali mavjud kurslarni ko'ring."

    if amount is None and mentions:
        code = mentions[0][2]
        if code == "UZS":
            return "Qaysi valyuta kursini ko'rmoqchisiz? Masalan: <code>USD kursi</code> yoki <code>EUR kursi</code>."
        try:
            return _rate_answer(db, code)
        except (LookupError, ValueError):
            return f"{code} kursi bazada topilmadi. <code>/rates</code> orqali mavjud valyutalarni ko'ring."

    if amount is not None and not mentions:
        return "Qaysi valyutada hisoblay? Masalan: <code>100 dollar qancha?</code> yoki <code>100 EUR USD</code>."

    answer = await _ask_openai(db, text)
    if answer:
        # Keep model output as plain text so it cannot inject Telegram HTML.
        from html import escape
        return escape(answer)

    return (
        "Men valyuta kurslari va hisob-kitoblarda yordam beraman. Masalan:\n"
        "• <code>100 dollar qancha?</code>\n"
        "• <code>50 EUR USD</code>\n"
        "• <code>USD kursi</code>\n\n"
        "Yoki <code>/help</code> ni bosing — bot imkoniyatlarini ko'rsataman."
    )
