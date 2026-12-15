"""Pluggable currency data providers (CBU official + optional secondary API)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional

import httpx

from config import get_settings


@dataclass(frozen=True)
class NormalizedRate:
    code: str
    numeric_code: Optional[str]
    name_uz: str
    name_ru: str
    name_en: str
    nominal: int
    rate: float
    diff: float
    rate_date: str
    source: str
    source_type: str  # 'cbu' | 'secondary' | 'base'


class CurrencyProvider(ABC):
    """Abstract base class for currency rate providers."""

    name: str

    @abstractmethod
    async def fetch_rates(self) -> List[NormalizedRate]:
        """Fetch and normalize all available rates."""


class CBUProvider(CurrencyProvider):
    """Official Central Bank of Uzbekistan JSON API provider."""

    name = "CBU"

    def __init__(self, api_url: Optional[str] = None, timeout: float = 15.0) -> None:
        settings = get_settings()
        self.api_url = api_url or settings.cbu_api_url
        self.timeout = timeout

    async def fetch_rates(self) -> List[NormalizedRate]:
        async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
            resp = await client.get(self.api_url)
            resp.raise_for_status()
            payload = resp.json()

        if not isinstance(payload, list):
            raise ValueError("CBU API returned unexpected payload format")

        results: List[NormalizedRate] = []
        for item in payload:
            code = str(item.get("Ccy", "")).strip().upper()
            if not code:
                continue
            nominal = max(1, int(float(str(item.get("Nominal", "1")).replace(",", "."))))
            rate = float(str(item.get("Rate", "0")).replace(",", "."))
            diff = float(str(item.get("Diff", "0")).replace(",", "."))
            if rate <= 0:
                continue
            results.append(
                NormalizedRate(
                    code=code,
                    numeric_code=str(item.get("Code", "")).strip() or None,
                    name_uz=str(item.get("CcyNm_UZ", code)).strip() or code,
                    name_ru=str(item.get("CcyNm_RU", code)).strip() or code,
                    name_en=str(item.get("CcyNm_EN", code)).strip() or code,
                    nominal=nominal,
                    rate=rate,
                    diff=diff,
                    rate_date=str(item.get("Date", "")).strip(),
                    source="O'zbekiston Respublikasi Markaziy banki (CBU)",
                    source_type="cbu",
                )
            )
        return results


class SecondaryProvider(CurrencyProvider):
    """Optional secondary provider for currencies absent from CBU (requires SECONDARY_API_KEY)."""

    name = "SecondaryAPI"

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_url: Optional[str] = None,
        timeout: float = 15.0,
    ) -> None:
        settings = get_settings()
        self.api_key = api_key if api_key is not None else settings.secondary_api_key
        self.api_url = (api_url or settings.secondary_api_url).rstrip("/")
        self.timeout = timeout

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    async def fetch_rates(self) -> List[NormalizedRate]:
        """Fetch rates against UZS from secondary provider if configured."""
        if not self.is_configured:
            return []

        url = f"{self.api_url}/{self.api_key}/latest/UZS"
        async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.json()

        if data.get("result") != "success":
            raise ValueError(f"Secondary API error: {data.get('error-type', 'unknown')}")

        conversion_rates = data.get("conversion_rates", {})
        date_str = str(data.get("time_last_update_utc", ""))[:16]
        results: List[NormalizedRate] = []
        for code, uzs_to_ccy in conversion_rates.items():
            ccy = str(code).strip().upper()
            if not ccy or ccy == "UZS":
                continue
            val = float(uzs_to_ccy)
            if val <= 0:
                continue
            # 1 CCY in UZS = 1 / (1 UZS in CCY)
            rate_in_uzs = round(1.0 / val, 4)
            results.append(
                NormalizedRate(
                    code=ccy,
                    numeric_code=None,
                    name_uz=ccy,
                    name_ru=ccy,
                    name_en=ccy,
                    nominal=1,
                    rate=rate_in_uzs,
                    diff=0.0,
                    rate_date=date_str,
                    source="Secondary Verified Provider",
                    source_type="secondary",
                )
            )
        return results
