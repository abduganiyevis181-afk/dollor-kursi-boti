const CBU_URL = "https://cbu.uz/uz/arkhiv-kursov-valyut/json/";

exports.handler = async (event) => {
  const params = event.queryStringParameters || {};
  const mode = params.mode || "bootstrap";

  try {
    if (mode === "history") {
      const code = String(params.code || "USD").trim().toUpperCase();
      if (!/^[A-Z]{3}$/.test(code)) {
        return {
          statusCode: 400,
          headers: { "Content-Type": "application/json; charset=utf-8" },
          body: JSON.stringify({ detail: "Valyuta kodi noto'g'ri" }),
        };
      }

      const requestedLimit = Number.parseInt(params.limit || "30", 10);
      const limit = Number.isFinite(requestedLimit)
        ? Math.min(30, Math.max(2, requestedLimit))
        : 30;
      const history = await fetchHistory(code, limit);
      return json(
        history,
        "public, max-age=300, s-maxage=3600, stale-while-revalidate=86400",
      );
    }

    const res = await fetch(CBU_URL);
    if (!res.ok) {
      return {
        statusCode: 502,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ detail: `CBU API xatosi: ${res.status}` }),
      };
    }

    const raw = await res.json();
    const nowIso = new Date().toISOString();
    const rates = raw
      .filter((item) => item.Ccy && parseFloat(item.Rate) > 0)
      .map((item) => {
        const rate = parseFloat(item.Rate);
        const diff = parseFloat(item.Diff || "0");
        const nominal = Math.max(1, parseInt(item.Nominal || "1", 10));
        const prev = rate - diff;
        return {
          currency_code: String(item.Ccy).trim().toUpperCase(),
          name_uz: item.CcyNm_UZ || item.Ccy,
          name_ru: item.CcyNm_RU || item.Ccy,
          name_en: item.CcyNm_EN || item.Ccy,
          rate,
          nominal,
          diff,
          diff_percent: prev > 0 ? Number(((diff / prev) * 100).toFixed(4)) : 0,
          rate_date: item.Date || "",
          source: "O'zbekiston Respublikasi Markaziy banki (CBU)",
          fetched_at: nowIso,
          updated_at: nowIso,
        };
      });

    const health = {
      status: "ok",
      service: "UZCURRENCY",
      currencies_count: rates.length + 1,
      last_sync: {
        provider: "CBU",
        status: "success",
        records_updated: rates.length,
        synced_at: nowIso,
        error_message: null,
      },
    };

    if (mode === "health") {
      return json(health);
    }
    if (mode === "rates") {
      return json(rates);
    }
    const usd_history = await fetchHistory("USD", 14);

    return json(
      { health, rates, usd_history },
      "public, max-age=300, s-maxage=900, stale-while-revalidate=3600",
    );
  } catch (err) {
    return {
      statusCode: 500,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ detail: err.message }),
    };
  }
};

async function fetchHistory(code, limit) {
  const candidateDates = [];
  const today = new Date();
  today.setUTCHours(0, 0, 0, 0);

  for (let offset = 0; offset < 120 && candidateDates.length < limit + 20; offset += 1) {
    const date = new Date(today);
    date.setUTCDate(today.getUTCDate() - offset);
    const weekday = date.getUTCDay();
    if (weekday === 0 || weekday === 6) continue;
    candidateDates.push(date.toISOString().slice(0, 10));
  }

  const pointsByDate = new Map();
  const batchSize = 8;
  for (let start = 0; start < candidateDates.length && pointsByDate.size < limit; start += batchSize) {
    const batch = candidateDates.slice(start, start + batchSize);
    const results = await Promise.all(
      batch.map(async (date) => {
        try {
          const response = await fetch(`${CBU_URL}${code}/${date}/`);
          if (!response.ok) return null;

          const payload = await response.json();
          const rows = Array.isArray(payload) ? payload : [payload];
          const item = rows.find((row) => String(row.Ccy || "").toUpperCase() === code);
          if (!item) return null;

          const rate = Number(String(item.Rate || "0").replace(",", "."));
          const nominal = Math.max(1, Number.parseInt(item.Nominal || "1", 10));
          if (!Number.isFinite(rate) || rate <= 0) return null;

          return {
            currency_code: code,
            rate,
            nominal,
            diff: Number(String(item.Diff || "0").replace(",", ".")) || 0,
            rate_date: item.Date || date,
            source: "O'zbekiston Respublikasi Markaziy banki (CBU)",
            recorded_at: new Date().toISOString(),
          };
        } catch {
          return null;
        }
      }),
    );

    for (const point of results) {
      if (point) pointsByDate.set(point.rate_date, point);
    }
  }

  return [...pointsByDate.values()]
    .sort((a, b) => parseCbuDate(a.rate_date) - parseCbuDate(b.rate_date))
    .slice(-limit);
}

function parseCbuDate(value) {
  const parts = String(value || "").split(".").map(Number);
  if (parts.length !== 3 || parts.some((part) => !Number.isFinite(part))) return 0;
  const [day, month, year] = parts;
  return Date.UTC(year, month - 1, day);
}

function json(data, cacheControl = "public, max-age=300") {
  return {
    statusCode: 200,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Access-Control-Allow-Origin": "*",
      "Cache-Control": cacheControl,
    },
    body: JSON.stringify(data),
  };
}
