const CBU_URL = "https://cbu.uz/uz/arkhiv-kursov-valyut/json/";

exports.handler = async (event) => {
  const params = event.queryStringParameters || {};
  const mode = params.mode || "bootstrap";

  try {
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
    if (mode === "history") {
      const code = String(params.code || "USD").toUpperCase();
      const item = rates.find((r) => r.currency_code === code);
      return json(
        item
          ? [
              {
                currency_code: code,
                rate: item.rate,
                nominal: item.nominal,
                diff: item.diff,
                rate_date: item.rate_date,
                source: item.source,
                recorded_at: item.updated_at,
              },
            ]
          : []
      );
    }

    const usd = rates.find((r) => r.currency_code === "USD");
    const usd_history = usd
      ? [
          {
            currency_code: "USD",
            rate: usd.rate,
            nominal: usd.nominal,
            diff: usd.diff,
            rate_date: usd.rate_date,
            source: usd.source,
            recorded_at: usd.updated_at,
          },
        ]
      : [];

    return json({ health, rates, usd_history });
  } catch (err) {
    return {
      statusCode: 500,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ detail: err.message }),
    };
  }
};

function json(data) {
  return {
    statusCode: 200,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Access-Control-Allow-Origin": "*",
      "Cache-Control": "public, max-age=300",
    },
    body: JSON.stringify(data),
  };
}
