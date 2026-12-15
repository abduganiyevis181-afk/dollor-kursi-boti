"""Security helpers: Telegram Mini App initData verification, admin auth, rate limiter."""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from collections import defaultdict, deque
from typing import Any, Deque, Dict, Optional
from urllib.parse import parse_qsl

from config import get_settings


def verify_telegram_init_data(
    init_data: str,
    bot_token: Optional[str] = None,
    max_age_seconds: int = 86400,
) -> Dict[str, Any]:
    """
    Verify Telegram WebApp initData signature using HMAC-SHA256.
    Raises ValueError if invalid, expired, or bot_token is missing.
    """
    token = bot_token if bot_token is not None else get_settings().bot_token
    if not token:
        raise ValueError("BOT_TOKEN is not configured on the server")
    if not init_data or not init_data.strip():
        raise ValueError("Missing initData")

    parsed = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = parsed.pop("hash", None)
    if not received_hash:
        raise ValueError("Missing hash in initData")

    auth_date_raw = parsed.get("auth_date")
    if auth_date_raw:
        try:
            auth_date = int(auth_date_raw)
        except ValueError as exc:
            raise ValueError("Invalid auth_date in initData") from exc
        if max_age_seconds > 0 and (time.time() - auth_date) > max_age_seconds:
            raise ValueError("initData has expired")

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
    secret_key = hmac.new(b"WebAppData", token.encode("utf-8"), hashlib.sha256).digest()
    computed_hash = hmac.new(
        secret_key, data_check_string.encode("utf-8"), hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(computed_hash, received_hash):
        raise ValueError("Invalid initData signature")

    user_data: Dict[str, Any] = {}
    if "user" in parsed:
        try:
            user_data = json.loads(parsed["user"])
        except json.JSONDecodeError as exc:
            raise ValueError("Malformed user JSON in initData") from exc

    return {
        "user": user_data,
        "auth_date": parsed.get("auth_date"),
        "query_id": parsed.get("query_id"),
    }


def is_admin_telegram_id(telegram_id: int) -> bool:
    settings = get_settings()
    return telegram_id in settings.admin_ids


class SlidingWindowRateLimiter:
    """Thread-safe / async-friendly in-memory sliding window rate limiter."""

    def __init__(self, max_requests: int = 120, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket = self._hits[key]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            return False
        bucket.append(now)
        return True
