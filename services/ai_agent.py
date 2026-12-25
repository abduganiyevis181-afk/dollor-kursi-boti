"""Gemini powered currency agent with database-backed currency tools."""
from __future__ import annotations

import html
import logging
import re
import time
import unicodedata
from typing import Any

import httpx
from sqlalchemy.orm import Session

from config import get_settings
from database.models import Currency, ExchangeRate
from services.currency_service import convert_currency

logger = logging.getLogger(__name__)

_ALIASES: dict[str, tuple[str, ...]] = {
    "USD": ("usd", "dollar", "dollor", "dollari", "aqsh dollari", "американский доллар", "доллар"),
    "UZS": ("uzs", "som", "so'm", "sum", "soum", "uzbek som", "узбекский сум", "сум"),
    "EUR": ("eur", "euro", "yevro", "евро"),
    "RUB": ("rub", "rubl", "ruble", "рубль", "рублей"),
    "GBP": ("gbp", "funt", "britan funti", "фунт"),
    "KZT": ("kzt", "tenge", "тенге"),
    "TRY": ("try", "turk lirasi", "lira", "лира"),
    "CNY": ("cny", "yuan", "юань"),
    "AED": ("aed", "dirham", "dihram", "dirxam", "дирхам"),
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
_GEMINI_HISTORY: dict[int, list[dict[str, Any]]] = {}
_PENDING_CONVERSIONS: dict[int, tuple[float, str, float]] = {}
_MAX_HISTORY_MESSAGES = 16
_MAX_HISTORY_USERS = 5000
_MAX_TOOL_ROUNDS = 3
_PENDING_TTL_SECONDS = 600

_FUNCTIONS: list[dict[str, Any]] = [
    {
        "name": "convert_currency",
        "description": "Calculate an exact conversion using the bot's saved official rates.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "amount": {"type": "NUMBER", "description": "Amount to convert"},
                "from_code": {"type": "STRING", "description": "Source ISO currency code, such as USD or UZS"},
                "to_code": {"type": "STRING", "description": "Target ISO currency code, such as UZS or AED"},
            },
            "required": ["amount", "from_code", "to_code"],
        },
    },
    {
        "name": "get_currency_rate",
        "description": "Get the latest saved official rate of one currency in UZS.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"currency_code": {"type": "STRING", "description": "ISO currency code"}},
            "required": ["currency_code"],
        },
    },
    {
        "name": "get_supported_currencies",
        "description": "Get the count and names of currencies supported by this bot.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
]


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
    return (
        f"💱 <b>{amount:,.2f} {source} = {result['result']:,.2f} {target}</b>\n\n"
        f"📐 1 {source} = {result['unit_rate']:,.4f} {target}\n"
        f"📅 Kurs sanasi: {result['from_rate_date']}\n"
        f"🏦 Manba: {result['from_source']}"
    )


def _rate_answer(db: Session, code: str) -> str:
    result = convert_currency(db, amount=1, from_code=code, to_code="UZS")
    return (
        f"📊 <b>Joriy rasmiy kurs</b>\n\n"
        f"1 {code} = <b>{result['result']:,.2f} UZS</b>\n"
        f"📅 Kurs sanasi: {result['from_rate_date']}\n"
        f"🏦 Manba: {result['from_source']}\n\n"
        "Hisoblash uchun, masalan, <code>100 dollar qancha?</code> deb yozing."
    )


def _plain_text(value: str) -> str:
    return re.sub(r"<[^>]*>", "", html.unescape(value)).strip()


def _remember_turn(user_id: int | None, user_text: str, answer: str) -> None:
    if user_id is None:
        return
    if user_id not in _GEMINI_HISTORY and len(_GEMINI_HISTORY) >= _MAX_HISTORY_USERS:
        _GEMINI_HISTORY.pop(next(iter(_GEMINI_HISTORY)))
    history = _GEMINI_HISTORY.setdefault(user_id, [])
    history.extend(
        [
            {"role": "user", "parts": [{"text": user_text[:1500]}]},
            {"role": "model", "parts": [{"text": _plain_text(answer)[:3500]}]},
        ]
    )
    _GEMINI_HISTORY[user_id] = history[-_MAX_HISTORY_MESSAGES:]


def _run_gemini_tool(db: Session, name: str, args: Any) -> dict[str, Any]:
    if not isinstance(args, dict):
        return {"error": "Invalid function arguments."}

    try:
        if name == "convert_currency":
            amount = float(args.get("amount", 0))
            if amount <= 0:
                return {"error": "Amount must be greater than zero."}
            return convert_currency(
                db,
                amount=amount,
                from_code=str(args.get("from_code", "")).upper(),
                to_code=str(args.get("to_code", "")).upper(),
            )

        if name == "get_currency_rate":
            code = str(args.get("currency_code", "")).strip().upper()
            return convert_currency(db, amount=1, from_code=code, to_code="UZS")

        if name == "get_supported_currencies":
            rows = (
                db.query(Currency)
                .filter(Currency.is_active.is_(True))
                .order_by(Currency.code)
                .all()
            )
            currencies = [{"code": row.code, "name": row.name_uz} for row in rows]
            return {"count": len(currencies), "currencies": currencies}
    except (LookupError, ValueError, TypeError) as exc:
        return {"error": str(exc)}

    return {"error": "Unknown function."}


def _gemini_instructions() -> str:
    return (
        "Sen UZCURRENCY Telegram botining Gemini AI valyuta agentisan. Foydalanuvchiga o'zbek tilida, "
        "qisqa va tabiiy javob ber; foydalanuvchi boshqa tilda yozsa, o'sha tilda javob ber. "
        "Oldingi xabarlar kontekstini saqla. Valyutalar soni yoki ro'yxati so'ralsa get_supported_currencies ishlat. "
        "Valyuta kursi so'ralsa get_currency_rate ishlat. Miqdor bir valyutadan boshqasiga aylantirilsa "
        "convert_currency ishlat va natijani o'zgartirmay ko'rsat. Yetishmayotgan summa yoki valyutani "
        "aniqlashtirib so'ra. Kursni o'ylab topma, kelajak kursini aniq deb aytma. Bu bot faqat valyuta, "
        "kurs va bot funksiyalari bo'yicha yordam beradi. Bot kurslarni O'zbekiston Markaziy banki "
        "ma'lumotlari asosida saqlaydi."
    )


async def _gemini_request(db: Session, contents: list[dict[str, Any]]) -> str | None:
    settings = get_settings()
    url = (
        settings.gemini_api_base_url.rstrip("/")
        + f"/models/{settings.gemini_model}:generateContent"
    )
    payload: dict[str, Any] = {
        "systemInstruction": {"parts": [{"text": _gemini_instructions()}]},
        "contents": contents,
        "tools": [{"functionDeclarations": _FUNCTIONS}],
        "toolConfig": {"functionCallingConfig": {"mode": "AUTO"}},
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 500},
    }

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=5.0)) as client:
            for _ in range(_MAX_TOOL_ROUNDS + 1):
                response = await client.post(
                    url,
                    headers={"x-goog-api-key": settings.gemini_api_key},
                    json=payload,
                )
                response.raise_for_status()
                body = response.json()
                candidates = body.get("candidates", []) if isinstance(body, dict) else []
                if not candidates or not isinstance(candidates[0], dict):
                    return None
                candidate_content = candidates[0].get("content", {})
                parts = candidate_content.get("parts", []) if isinstance(candidate_content, dict) else []
                function_calls = [
                    part["functionCall"]
                    for part in parts
                    if isinstance(part, dict) and isinstance(part.get("functionCall"), dict)
                ]

                if not function_calls:
                    answer = "\n".join(
                        part["text"]
                        for part in parts
                        if isinstance(part, dict)
                        and isinstance(part.get("text"), str)
                        and not part.get("thought")
                    ).strip()
                    return answer[:3500] if answer else None

                # Keep Gemini's exact function-call part, including any signature fields.
                contents.append(candidate_content)
                function_responses = []
                for call in function_calls:
                    function_name = call.get("name", "")
                    function_responses.append(
                        {
                            "functionResponse": {
                                "name": function_name,
                                "response": _run_gemini_tool(db, function_name, call.get("args", {})),
                            }
                        }
                    )
                contents.append({"role": "user", "parts": function_responses})
                payload["contents"] = contents
    except (httpx.HTTPError, AttributeError, KeyError, TypeError, ValueError) as exc:
        logger.warning("Gemini request failed: %s", exc)
        return None

    return None


async def _ask_gemini(db: Session, user_text: str, user_id: int | None) -> str | None:
    settings = get_settings()
    if not settings.gemini_api_key:
        return None

    contents = list(_GEMINI_HISTORY.get(user_id, [])) if user_id is not None else []
    contents.append({"role": "user", "parts": [{"text": user_text[:1500]}]})
    answer = await _gemini_request(db, contents)
    if answer:
        _remember_turn(user_id, user_text, answer)
    return answer


async def reply_to_user(db: Session, text: str, user_id: int | None = None) -> str:
    """Answer naturally with Gemini and use database rates for all exact currency facts."""
    settings = get_settings()
    mentions = _currency_mentions(text, db)
    amount = _parse_amount(text)
    unique_codes: list[str] = []
    for _, _, code in mentions:
        if code not in unique_codes:
            unique_codes.append(code)

    pending = _PENDING_CONVERSIONS.get(user_id) if user_id is not None else None
    if pending and time.monotonic() - pending[2] > _PENDING_TTL_SECONDS:
        _PENDING_CONVERSIONS.pop(user_id, None)
        pending = None

    if amount is None and pending and len(unique_codes) == 1:
        pending_amount, source, _ = pending
        target = unique_codes[0]
        if target == source:
            return (
                f"{pending_amount:,.2f} {source} summasi allaqachon {source}da. "
                "Qaysi boshqa valyutaga aylantiray? Masalan: <code>dirham</code> yoki <code>dollar</code>."
            )
        try:
            result = _format_conversion(db, pending_amount, source, target)
            _PENDING_CONVERSIONS.pop(user_id, None)
            _remember_turn(user_id, text, result)
            return result
        except (LookupError, ValueError):
            pass

    if _is_conversion_request(text, amount, mentions):
        if len(unique_codes) >= 2:
            source, target = unique_codes[0], unique_codes[1]
        elif unique_codes[0] != "UZS":
            source, target = unique_codes[0], "UZS"
        elif settings.gemini_api_key:
            answer = await _ask_gemini(db, text, user_id)
            if answer:
                return html.escape(answer)
            if user_id is not None:
                _PENDING_CONVERSIONS[user_id] = (amount, "UZS", time.monotonic())
            return "Qaysi valyutaga aylantiray? Masalan: <code>100 000 so'm dollar qancha?</code>"
        else:
            if user_id is not None:
                _PENDING_CONVERSIONS[user_id] = (amount, "UZS", time.monotonic())
            return "Qaysi valyutaga aylantiray? Masalan: <code>100 000 so'm dollar qancha?</code>"
        try:
            answer = _format_conversion(db, amount, source, target)
            if user_id is not None:
                _PENDING_CONVERSIONS.pop(user_id, None)
            _remember_turn(user_id, text, answer)
            return answer
        except (LookupError, ValueError):
            return f"Kechirasiz, {source} yoki {target} uchun kurs topilmadi. <code>/rates</code> orqali mavjud kurslarni ko'ring."

    if amount is None and len(unique_codes) == 1:
        code = unique_codes[0]
        has_context = user_id is not None and bool(_GEMINI_HISTORY.get(user_id))
        if settings.gemini_api_key and has_context:
            answer = await _ask_gemini(db, text, user_id)
            if answer:
                return html.escape(answer)
        if code == "UZS":
            return "Qaysi valyutaga aylantiray? Masalan: <code>100 000 so'm dollar qancha?</code>"
        try:
            answer = _rate_answer(db, code)
            _remember_turn(user_id, text, answer)
            return answer
        except (LookupError, ValueError):
            pass

    answer = await _ask_gemini(db, text, user_id)
    if answer:
        return html.escape(answer)

    if amount is not None and not unique_codes:
        return "Qaysi valyutada hisoblay? Masalan: <code>100 dollar qancha?</code> yoki <code>100 EUR USD</code>."

    if not settings.gemini_api_key:
        return (
            "Gemini AI ishlashi uchun <code>GEMINI_API_KEY</code> kerak. Kalitni "
            "<a href=\"https://aistudio.google.com/app/apikey\">Google AI Studio</a> dan olib "
            "<code>.env</code> ga qo'shing, so'ng botni qayta ishga tushiring.\n\n"
            "Hozircha: <code>100 dollar qancha?</code>"
        )
    return (
        "Gemini API'ga ulanib bo'lmadi. <code>GEMINI_API_KEY</code> va <code>GEMINI_MODEL</code> "
        "sozlamalarini tekshiring. Kurs hisoblash uchun <code>100 dollar qancha?</code> deb yozing."
    )
