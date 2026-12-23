const CBU_URL = "https://cbu.uz/uz/arkhiv-kursov-valyut/json/";

async function fetchCbuRates() {
  const res = await fetch(CBU_URL, {
    cf: { cacheTtl: 900, cacheEverything: true },
  });
  if (!res.ok) throw new Error(`CBU API error: ${res.status}`);
  const raw = await res.json();
  const nowIso = new Date().toISOString();

  return raw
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
        is_manual_override: false,
        manual_rate: null,
        manual_note: null,
        fetched_at: nowIso,
        updated_at: nowIso,
      };
    });
}

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Access-Control-Allow-Origin": "*",
    },
  });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname;

    if (path === "/") {
      return Response.redirect(`${url.origin}/miniapp/`, 302);
    }

    if (path === "/api/health") {
      const rates = await fetchCbuRates().catch(() => []);
      return jsonResponse({
        status: "ok",
        service: "UZCURRENCY",
        currencies_count: rates.length + 1,
        last_sync: {
          provider: "CBU",
          status: "success",
          records_updated: rates.length,
          synced_at: new Date().toISOString(),
          error_message: null,
        },
      });
    }

    if (path === "/api/rates") {
      const rates = await fetchCbuRates();
      return jsonResponse(rates);
    }

    if (path === "/api/miniapp/bootstrap") {
      const rates = await fetchCbuRates();
      const usd = rates.find((r) => r.currency_code === "USD");
      const usdHistory = usd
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
      return jsonResponse({
        health: {
          status: "ok",
          service: "UZCURRENCY",
          currencies_count: rates.length + 1,
          last_sync: {
            provider: "CBU",
            status: "success",
            records_updated: rates.length,
            synced_at: new Date().toISOString(),
            error_message: null,
          },
        },
        rates,
        usd_history: usdHistory,
      });
    }

    if (path === "/api/convert") {
      const amount = parseFloat(url.searchParams.get("amount") || "0");
      const fromCode = (url.searchParams.get("from") || "USD").toUpperCase();
      const toCode = (url.searchParams.get("to") || "UZS").toUpperCase();
      const rates = await fetchCbuRates();
      const getRate = (code) =>
        code === "UZS"
          ? { currency_code: "UZS", rate: 1, nominal: 1, rate_date: "BASE", source: "UZS" }
          : rates.find((r) => r.currency_code === code);
      const src = getRate(fromCode);
      const dst = getRate(toCode);
      if (!src || !dst) return jsonResponse({ detail: "Valyuta topilmadi" }, 404);
      const uzs = amount * (src.rate / src.nominal);
      const result = (uzs / dst.rate) * dst.nominal;
      const unitRate = src.rate / src.nominal / (dst.rate / dst.nominal);
      return jsonResponse({
        amount,
        from_currency: fromCode,
        to_currency: toCode,
        result: Number(result.toFixed(4)),
        uzs_intermediate: Number(uzs.toFixed(4)),
        unit_rate: Number(unitRate.toFixed(6)),
        from_rate_date: src.rate_date,
        to_rate_date: dst.rate_date,
        from_source: src.source,
        to_source: dst.source,
        used_manual_override: false,
      });
    }

    if (path.startsWith("/api/history/")) {
      const code = path.split("/").pop().toUpperCase();
      const rates = await fetchCbuRates();
      const item = rates.find((r) => r.currency_code === code);
      if (!item) return jsonResponse([]);
      return jsonResponse([
        {
          currency_code: code,
          rate: item.rate,
          nominal: item.nominal,
          diff: item.diff,
          rate_date: item.rate_date,
          source: item.source,
          recorded_at: item.updated_at,
        },
      ]);
    }

    if (path.startsWith("/miniapp")) {
      const stripped = path.replace(/^\/miniapp/, "") || "/";
      const assetUrl = new URL(stripped, url.origin);
      return env.ASSETS.fetch(new Request(assetUrl.toString(), request));
    }

    return env.ASSETS.fetch(request);
  },
};
