/* UZCURRENCY Telegram Mini App Logic */
const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
if (tg) {
  tg.ready();
  tg.expand();
  if (tg.setHeaderColor) tg.setHeaderColor("#060b16");
  if (tg.setBackgroundColor) tg.setBackgroundColor("#060b16");
}

const CACHE_KEY = "uzcurrency_rates_cache_v1";

const state = {
  rates: [],
  favorites: new Set(),
};

const TOP_CODES = ["USD", "EUR", "RUB", "GBP"];
const SHORT_CURRENCY_NAMES = {
  UZS: "So'm",
  USD: "AQSH",
  EUR: "Yevropa",
  RUB: "Rossiya",
  GBP: "Britaniya",
  AED: "BAA",
};

const COUNTRY_META = {
  UZS: { flag: "🇺🇿", name: "O'zbekiston", aliases: "uzbekistan ozbekiston som" },
  USD: { flag: "🇺🇸", name: "Amerika", aliases: "aqsh usa united states dollar" },
  EUR: { flag: "🇪🇺", name: "Yevropa", aliases: "evro europe" },
  RUB: { flag: "🇷🇺", name: "Rossiya", aliases: "russia rubl" },
  GBP: { flag: "🇬🇧", name: "Britaniya", aliases: "angliya uk funt" },
  SAR: { flag: "🇸🇦", name: "Saudiya Arabistoni", aliases: "arabiston rial makka" },
  AED: { flag: "🇦🇪", name: "BAA (Dubay)", aliases: "arabiston amirliklari dubai dirham" },
  TRY: { flag: "🇹🇷", name: "Turkiya", aliases: "turkey lira" },
  KZT: { flag: "🇰🇿", name: "Qozog'iston", aliases: "kazakhstan tenge" },
  CNY: { flag: "🇨🇳", name: "Xitoy", aliases: "china yuan" },
  CUP: { flag: "🇨🇺", name: "Kuba", aliases: "cuba peso" },
  JPY: { flag: "🇯🇵", name: "Yaponiya", aliases: "japan iyena" },
  KRW: { flag: "🇰🇷", name: "Jan. Koreya", aliases: "korea von" },
  CHF: { flag: "🇨🇭", name: "Shveytsariya", aliases: "switzerland frank" },
  INR: { flag: "🇮🇳", name: "Hindiston", aliases: "india rupiya" },
  ISK: { flag: "🇮🇸", name: "Islandiya", aliases: "iceland krona" },
  CAD: { flag: "🇨🇦", name: "Kanada", aliases: "canada" },
  AUD: { flag: "🇦🇺", name: "Avstraliya", aliases: "australia" },
  SGD: { flag: "🇸🇬", name: "Singapur", aliases: "singapore" },
  KGS: { flag: "🇰🇬", name: "Qirg'iziston", aliases: "kyrgyzstan som" },
  KHR: { flag: "🇰🇭", name: "Kambodja", aliases: "cambodia riel" },
  LAK: { flag: "🇱🇦", name: "Laos", aliases: "lao kip" },
  LBP: { flag: "🇱🇧", name: "Livan", aliases: "lebanon lira" },
  LYD: { flag: "🇱🇾", name: "Liviya", aliases: "libya dinor" },
  TJS: { flag: "🇹🇯", name: "Tojikiston", aliases: "tajikistan somoni" },
  TMT: { flag: "🇹🇲", name: "Turkmaniston", aliases: "turkmenistan manat" },
  AZN: { flag: "🇦🇿", name: "Ozarbayjon", aliases: "azerbaijan manat" },
  GEL: { flag: "🇬🇪", name: "Gruziya", aliases: "georgia lari" },
  UAH: { flag: "🇺🇦", name: "Ukraina", aliases: "ukraine grivna" },
  BYN: { flag: "🇧🇾", name: "Belarus", aliases: "belarus rubl" },
  PLN: { flag: "🇵🇱", name: "Polsha", aliases: "poland zloty" },
  CZK: { flag: "🇨🇿", name: "Chexiya", aliases: "czech krona" },
  SEK: { flag: "🇸🇪", name: "Shvetsiya", aliases: "sweden krona" },
  NOK: { flag: "🇳🇴", name: "Norvegiya", aliases: "norway krona" },
  DKK: { flag: "🇩🇰", name: "Daniya", aliases: "denmark krona" },
  HUF: { flag: "🇭🇺", name: "Vengriya", aliases: "hungary forint" },
  RON: { flag: "🇷🇴", name: "Ruminiya", aliases: "romania ley" },
  BGN: { flag: "🇧🇬", name: "Bolgariya", aliases: "bulgaria lev" },
  RSD: { flag: "🇷🇸", name: "Serbiya", aliases: "serbia dinor" },
  MDL: { flag: "🇲🇩", name: "Moldova", aliases: "moldova ley" },
  MMK: { flag: "🇲🇲", name: "Myanma", aliases: "myanmar kyat" },
  AMD: { flag: "🇦🇲", name: "Armaniston", aliases: "armenia dram" },
  ILS: { flag: "🇮🇱", name: "Isroil", aliases: "israel shekel" },
  EGP: { flag: "🇪🇬", name: "Misr", aliases: "egypt funt" },
  QAR: { flag: "🇶🇦", name: "Qatar", aliases: "arabiston rial" },
  KWD: { flag: "🇰🇼", name: "Quvayt", aliases: "arabiston kuwait dinor" },
  OMR: { flag: "🇴🇲", name: "Ummon", aliases: "arabiston oman rial" },
  BHD: { flag: "🇧🇭", name: "Bahrayn", aliases: "arabiston bahrain dinor" },
  BND: { flag: "🇧🇳", name: "Bruney", aliases: "brunei dollar" },
  JOD: { flag: "🇯🇴", name: "Iordaniya", aliases: "jordan dinor" },
  IQD: { flag: "🇮🇶", name: "Iroq", aliases: "iraq dinor" },
  IRR: { flag: "🇮🇷", name: "Eron", aliases: "iran rial" },
  AFN: { flag: "🇦🇫", name: "Afg'oniston", aliases: "afghanistan" },
  PKR: { flag: "🇵🇰", name: "Pokiston", aliases: "pakistan rupiya" },
  BDT: { flag: "🇧🇩", name: "Bangladesh", aliases: "taka" },
  SDG: { flag: "🇸🇩", name: "Sudan", aliases: "sudanese pound" },
  SYP: { flag: "🇸🇾", name: "Suriya", aliases: "syria pound" },
  MYR: { flag: "🇲🇾", name: "Malayziya", aliases: "malaysia ringgit" },
  IDR: { flag: "🇮🇩", name: "Indoneziya", aliases: "indonesia rupiya" },
  THB: { flag: "🇹🇭", name: "Tailand", aliases: "thailand bat" },
  VND: { flag: "🇻🇳", name: "Vyetnam", aliases: "vietnam dong" },
  PHP: { flag: "🇵🇭", name: "Filippin", aliases: "philippines peso" },
  HKD: { flag: "🇭🇰", name: "Gonkong", aliases: "hong kong" },
  TWD: { flag: "🇹🇼", name: "Tayvan", aliases: "taiwan" },
  MNT: { flag: "🇲🇳", name: "Mo'g'uliston", aliases: "mongolia tugrik" },
  BRL: { flag: "🇧🇷", name: "Braziliya", aliases: "brazil real" },
  MXN: { flag: "🇲🇽", name: "Meksika", aliases: "mexico peso" },
  ARS: { flag: "🇦🇷", name: "Argentina", aliases: "peso" },
  ZAR: { flag: "🇿🇦", name: "JAR", aliases: "janubiy afrika rend" },
  MAD: { flag: "🇲🇦", name: "Marokash", aliases: "morocco dirham" },
  TND: { flag: "🇹🇳", name: "Tunis", aliases: "tunisia dinor" },
  DZD: { flag: "🇩🇿", name: "Jazoir", aliases: "algeria dinor" },
  NZD: { flag: "🇳🇿", name: "Yangi Zelandiya", aliases: "new zealand" },
  UYU: { flag: "🇺🇾", name: "Urugvay", aliases: "uruguay peso" },
  VES: { flag: "🇻🇪", name: "Venesuela", aliases: "venezuela bolivar" },
  YER: { flag: "🇾🇪", name: "Yaman", aliases: "yemen rial" },
  XDR: { flag: "🌐", name: "SDR (XVJ)", aliases: "imf" },
};

function getCcyMeta(code, fallbackName = "") {
  const m = COUNTRY_META[code];
  if (m) return m;
  const shortFallback = (fallbackName || code).split(" ").slice(0, 2).join(" ");
  return { flag: "🏳️", name: shortFallback, aliases: "" };
}

function formatCcyOption(code, fallbackName = "") {
  const m = getCcyMeta(code, fallbackName);
  const shortName = SHORT_CURRENCY_NAMES[code] || m.name.split(/[\s(]/)[0] || code;
  return `${code} · ${shortName}`;
}

function authHeaders() {
  const initData = tg && tg.initData ? tg.initData : "";
  return initData ? { "X-Telegram-Init-Data": initData } : {};
}

async function apiGet(path, auth = false, retries = 2) {
  let lastErr = null;
  for (let attempt = 0; attempt <= retries; attempt++) {
    try {
      const res = await fetch(path, {
        headers: auth ? authHeaders() : {},
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: `Server xatosi (${res.status})` }));
        throw new Error(err.detail || `Server xatosi (${res.status})`);
      }
      return await res.json();
    } catch (err) {
      lastErr = err;
      if (attempt < retries) {
        await new Promise((r) => setTimeout(r, 400 * (attempt + 1)));
      }
    }
  }
  throw lastErr || new Error("Tarmoq xatoligi");
}

async function apiPost(path, body, auth = true) {
  const res = await fetch(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(auth ? authHeaders() : {}),
    },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: `Server xatosi (${res.status})` }));
    throw new Error(err.detail || `Server xatosi (${res.status})`);
  }
  return res.json();
}

async function apiDelete(path, auth = true) {
  const res = await fetch(path, {
    method: "DELETE",
    headers: auth ? authHeaders() : {},
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: `Server xatosi (${res.status})` }));
    throw new Error(err.detail || `Server xatosi (${res.status})`);
  }
  return res.json();
}

function fmtNum(val, decimals = 2) {
  return Number(val).toLocaleString("uz-UZ", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

function diffBadge(diff, pct) {
  if (diff > 0) return `<span class="diff-badge diff-up">+${fmtNum(diff)} (+${pct.toFixed(2)}%)</span>`;
  if (diff < 0) return `<span class="diff-badge diff-down">${fmtNum(diff)} (${pct.toFixed(2)}%)</span>`;
  return `<span class="diff-badge diff-flat">0.00 (0.00%)</span>`;
}

function findRateInfo(code) {
  if (code === "UZS") {
    return {
      currency_code: "UZS",
      rate: 1.0,
      nominal: 1,
      rate_date: state.rates[0]?.rate_date || "BASE",
    };
  }
  return state.rates.find((r) => r.currency_code === code) || null;
}

function computeLocalConversion(amount, fromCode, toCode) {
  const src = findRateInfo(fromCode);
  const dst = findRateInfo(toCode);
  if (!src || !dst) return null;
  const uzsIntermediate = amount * (src.rate / src.nominal);
  const result = (uzsIntermediate / dst.rate) * dst.nominal;
  const unitRate = (src.rate / src.nominal) / (dst.rate / dst.nominal);
  return {
    amount,
    from_currency: fromCode,
    to_currency: toCode,
    result,
    unit_rate: unitRate,
    from_rate_date: src.rate_date,
  };
}

function switchView(name) {
  document.querySelectorAll(".view").forEach((el) => el.classList.remove("active"));
  document.querySelectorAll(".nav-item").forEach((el) => el.classList.remove("active"));
  const view = document.getElementById(`view-${name}`);
  if (view) view.classList.add("active");
  const nav = document.querySelector(`.nav-item[data-nav="${name}"]`);
  if (nav) nav.classList.add("active");

  if (name === "charts") loadMainChart(document.getElementById("chartCcySelect").value || "USD");
  if (name === "history") loadHistory(document.getElementById("historyCcySelect").value || "USD");
  if (name === "favorites") renderFavorites();
}

function populateSelects() {
  if (!state.rates.length) return;
  const nameMap = { UZS: "O'zbekiston so'mi" };
  state.rates.forEach((r) => {
    nameMap[r.currency_code] = r.name_uz || r.currency_code;
  });

  const codes = ["UZS", ...state.rates.map((r) => r.currency_code)];
  const selectors = ["quickFrom", "quickTo", "convFrom", "convTo"];
  selectors.forEach((id) => {
    const sel = document.getElementById(id);
    const prev = sel.value;
    sel.innerHTML = codes
      .map((c) => `<option value="${c}">${formatCcyOption(c, nameMap[c])}</option>`)
      .join("");
    if (prev && codes.includes(prev)) {
      sel.value = prev;
    } else if (id.endsWith("From")) {
      sel.value = "USD";
    } else {
      sel.value = "UZS";
    }
  });

  const nonUzs = state.rates.map((r) => r.currency_code);
  ["historyCcySelect", "chartCcySelect"].forEach((id) => {
    const sel = document.getElementById(id);
    const prev = sel.value;
    sel.innerHTML = nonUzs
      .map((c) => `<option value="${c}">${formatCcyOption(c, nameMap[c])}</option>`)
      .join("");
    sel.value = prev && nonUzs.includes(prev) ? prev : "USD";
  });
}

function renderHome() {
  const container = document.getElementById("homeTopCards");
  const featured = TOP_CODES.map((c) => state.rates.find((r) => r.currency_code === c)).filter(Boolean);
  if (!featured.length) {
    container.innerHTML = `<div class="empty-state">Kurslar topilmadi</div>`;
    return;
  }
  document.getElementById("homeDatePill").textContent = featured[0].rate_date || "CBU";
  container.innerHTML = featured
    .map((r) => {
      const m = getCcyMeta(r.currency_code, r.name_uz);
      return `
      <div class="rate-card">
        <div class="rate-card-top">
          <span class="ccy-code">${m.flag} ${r.currency_code}</span>
          ${diffBadge(r.diff, r.diff_percent)}
        </div>
        <div class="rate-val">${fmtNum(r.rate)} <small class="muted">UZS</small></div>
        <div class="rate-name">${m.name} • ${r.nominal} ${r.currency_code}</div>
      </div>`;
    })
    .join("");
}

function runConvert(amountId, fromId, toId, outId, metaId = null) {
  const rawVal = document.getElementById(amountId).value;
  const amount = rawVal === "" ? 0 : parseFloat(rawVal);
  const from = document.getElementById(fromId).value;
  const to = document.getElementById(toId).value;

  if (!from || !to) return;
  if (isNaN(amount) || amount < 0) {
    document.getElementById(outId).textContent = "0.00 " + to;
    return;
  }

  const res = computeLocalConversion(amount, from, to);
  if (!res) return;

  document.getElementById(outId).textContent = `${fmtNum(res.result)} ${res.to_currency}`;
  if (metaId) {
    document.getElementById(metaId).textContent =
      `1 ${res.from_currency} = ${fmtNum(res.unit_rate, 4)} ${res.to_currency} • Sana: ${res.from_rate_date}`;
  } else {
    document.getElementById("quickRateLabel").textContent =
      `1 ${res.from_currency} = ${fmtNum(res.unit_rate, 2)} ${res.to_currency}`;
  }
}

function renderAllRates(filter = "") {
  const list = document.getElementById("allRatesList");
  const term = filter.trim().toLowerCase();
  const filtered = state.rates.filter((r) => {
    if (!term) return true;
    const m = getCcyMeta(r.currency_code, r.name_uz);
    return (
      r.currency_code.toLowerCase().includes(term) ||
      (r.name_uz || "").toLowerCase().includes(term) ||
      (r.name_en || "").toLowerCase().includes(term) ||
      m.name.toLowerCase().includes(term) ||
      (m.aliases || "").toLowerCase().includes(term)
    );
  });
  document.getElementById("ratesCountPill").textContent = `${filtered.length} ta`;
  if (!filtered.length) {
    list.innerHTML = `<div class="empty-state">Mos valyuta topilmadi</div>`;
    return;
  }
  list.innerHTML = filtered
    .map((r) => {
      const isFav = state.favorites.has(r.currency_code);
      const m = getCcyMeta(r.currency_code, r.name_uz);
      return `
        <div class="rate-row">
          <div class="rate-row-left">
            <strong>${m.flag} ${m.name} - ${r.currency_code} <small class="muted">(${r.nominal})</small></strong>
            <span class="muted">${r.name_uz}</span>
          </div>
          <div class="rate-row-right">
            <div>
              <div><strong>${fmtNum(r.rate)} UZS</strong></div>
              ${diffBadge(r.diff, r.diff_percent)}
            </div>
            <button class="fav-btn" data-fav="${r.currency_code}">${isFav ? "⭐" : "☆"}</button>
          </div>
        </div>`;
    })
    .join("");

  list.querySelectorAll(".fav-btn").forEach((btn) => {
    btn.addEventListener("click", () => toggleFavorite(btn.dataset.fav));
  });
}

const FAVS_CACHE_KEY = "uzcurrency_favs_v1";

function loadLocalFavs() {
  try {
    const raw = localStorage.getItem(FAVS_CACHE_KEY);
    if (raw) {
      const arr = JSON.parse(raw);
      if (Array.isArray(arr)) state.favorites = new Set(arr);
    }
  } catch {
    // ignore
  }
}

function saveLocalFavs() {
  try {
    localStorage.setItem(FAVS_CACHE_KEY, JSON.stringify([...state.favorites]));
  } catch {
    // ignore
  }
}

loadLocalFavs();

async function toggleFavorite(code) {
  const wasFav = state.favorites.has(code);
  if (wasFav) state.favorites.delete(code);
  else state.favorites.add(code);
  saveLocalFavs();
  renderAllRates(document.getElementById("ratesSearch").value);
  renderFavorites();

  if (tg && tg.initData) {
    try {
      if (wasFav) await apiDelete(`/api/favorites/${code}`);
      else await apiPost("/api/favorites", { currency_code: code });
    } catch {
      // Static/Netlify hosting has no SQLite backend; localStorage already saved it
    }
  }
}

function renderFavorites() {
  const list = document.getElementById("favoritesList");
  const showingExamples = state.favorites.size === 0;
  const rows = showingExamples
    ? state.rates.filter((r) => ["USD", "EUR", "RUB"].includes(r.currency_code))
    : state.rates.filter((r) => state.favorites.has(r.currency_code));
  const hint = showingExamples
    ? `<div class="empty-state">Boshlash uchun misol valyutalar. ⭐ tugmasini bosib sevimlilaringizga qo'shing.</div>`
    : "";
  if (!rows.length) {
    list.innerHTML = `${hint}<div class="empty-state">Valyuta ma'lumotlari yuklanmoqda...</div>`;
    return;
  }
  list.innerHTML = hint + rows
    .map((r) => {
      const m = getCcyMeta(r.currency_code, r.name_uz);
      const isFav = state.favorites.has(r.currency_code);
      return `
      <div class="rate-row">
        <div class="rate-row-left">
          <strong>${m.flag} ${m.name} - ${r.currency_code}</strong>
          <span class="muted">${r.name_uz}</span>
        </div>
        <div class="rate-row-right">
          <div>
            <div><strong>${fmtNum(r.rate)} UZS</strong></div>
            ${diffBadge(r.diff, r.diff_percent)}
          </div>
          <button class="fav-btn" data-fav="${r.currency_code}" aria-label="${isFav ? "Sevimlidan olib tashlash" : "Sevimliga qo'shish"}">${isFav ? "⭐" : "☆"}</button>
        </div>
      </div>`;
    })
    .join("");
  list.querySelectorAll(".fav-btn").forEach((btn) => {
    btn.addEventListener("click", () => toggleFavorite(btn.dataset.fav));
  });
}

function normalizeHistoryPoints(payload, code) {
  let points = Array.isArray(payload)
    ? payload
    : code === "USD" && Array.isArray(payload?.usd_history) && payload.usd_history.length
      ? payload.usd_history
      : Array.isArray(payload?.rates)
        ? payload.rates.filter((point) => point.currency_code === code)
        : [];

  points = points.filter((point) => Number.isFinite(Number(point.rate)) && Number(point.rate) > 0);
  if (points.length === 1) {
    const current = points[0];
    const rate = Number(current.rate);
    const diff = Number(current.diff || 0);
    const previousRate = rate - diff;
    if (Number.isFinite(previousRate) && previousRate > 0) {
      points = [
        { ...current, rate: previousRate, rate_date: "Oldingi kurs" },
        current,
      ];
    }
  }
  return points;
}

async function getHistoryPoints(code, limit = 30) {
  const payload = await apiGet(`/api/history/${code}?limit=${limit}`);
  return normalizeHistoryPoints(payload, code);
}

async function loadHistory(code) {
  const box = document.getElementById("historyList");
  box.innerHTML = `<div class="empty-state">Yuklanmoqda...</div>`;
  try {
    const points = await getHistoryPoints(code);
    if (!points.length) {
      box.innerHTML = `<div class="empty-state">Tarixiy yozuvlar topilmadi</div>`;
      return;
    }
    box.innerHTML = [...points]
      .reverse()
      .map(
        (p) => `
        <div class="history-row">
          <span>📅 ${p.rate_date}</span>
          <strong>${fmtNum(p.rate)} UZS</strong>
        </div>`
      )
      .join("");
  } catch (err) {
    box.innerHTML = `<div class="empty-state">${err.message}</div>`;
  }
}

function drawRateChart(canvasId, points, code) {
  const canvas = document.getElementById(canvasId);
  const width = Math.max(canvas.clientWidth, 240);
  const height = Math.max(canvas.clientHeight, 120);
  const ratio = Math.min(window.devicePixelRatio || 1, 3);
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);

  const ctx = canvas.getContext("2d");
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.clearRect(0, 0, width, height);
  ctx.font = "11px system-ui, sans-serif";
  ctx.textBaseline = "middle";

  if (!points.length) {
    ctx.fillStyle = "#94a3b8";
    ctx.textAlign = "center";
    ctx.fillText("Tarixiy ma'lumot topilmadi", width / 2, height / 2);
    return;
  }

  const values = points.map((point) => Number(point.rate));
  const low = Math.min(...values);
  const high = Math.max(...values);
  const padding = Math.max((high - low) * 0.12, Math.abs(high) * 0.001, 0.01);
  const min = low - padding;
  const max = high + padding;
  const plot = { left: 62, right: width - 12, top: 12, bottom: height - 26 };
  const plotHeight = Math.max(1, plot.bottom - plot.top);
  const plotWidth = Math.max(1, plot.right - plot.left);
  const xAt = (index) =>
    points.length === 1 ? plot.left + plotWidth / 2 : plot.left + (index / (points.length - 1)) * plotWidth;
  const yAt = (value) => plot.bottom - ((value - min) / (max - min)) * plotHeight;

  ctx.textAlign = "right";
  for (let i = 0; i < 4; i += 1) {
    const y = plot.top + (plotHeight * i) / 3;
    const value = max - ((max - min) * i) / 3;
    ctx.strokeStyle = "rgba(148, 163, 184, 0.16)";
    ctx.beginPath();
    ctx.moveTo(plot.left, y);
    ctx.lineTo(plot.right, y);
    ctx.stroke();
    ctx.fillStyle = "#94a3b8";
    ctx.fillText(value.toLocaleString("uz-UZ", { maximumFractionDigits: 2 }), plot.left - 8, y);
  }

  ctx.beginPath();
  points.forEach((point, index) => {
    const x = xAt(index);
    const y = yAt(Number(point.rate));
    if (index === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.lineTo(xAt(points.length - 1), plot.bottom);
  ctx.lineTo(xAt(0), plot.bottom);
  ctx.closePath();
  ctx.fillStyle = "rgba(56, 189, 248, 0.12)";
  ctx.fill();

  ctx.beginPath();
  points.forEach((point, index) => {
    const x = xAt(index);
    const y = yAt(Number(point.rate));
    if (index === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.strokeStyle = "#38bdf8";
  ctx.lineWidth = 2.5;
  ctx.stroke();

  ctx.fillStyle = "#38bdf8";
  points.forEach((point, index) => {
    ctx.beginPath();
    ctx.arc(xAt(index), yAt(Number(point.rate)), 2.5, 0, Math.PI * 2);
    ctx.fill();
  });

  const labelIndexes = [...new Set([0, Math.floor((points.length - 1) / 2), points.length - 1])];
  ctx.fillStyle = "#94a3b8";
  ctx.textAlign = "center";
  labelIndexes.forEach((index) => {
    const label = String(points[index].rate_date || "");
    ctx.fillText(label.match(/^\d{2}\.\d{2}\.\d{4}$/) ? label.slice(0, 5) : label, xAt(index), height - 10);
  });
  canvas.setAttribute("aria-label", `${code} valyutasining tarixiy kurs grafigi`);
}

async function renderChart(canvasId, code) {
  const points = await getHistoryPoints(code);
  drawRateChart(canvasId, points, code);
}

async function loadMainChart(code) {
  try {
    await renderChart("mainChart", code);
  } catch {
    drawRateChart("mainChart", [], code);
  }
}

function applyRatesAndRender(rates, statusText) {
  state.rates = rates;
  document.getElementById("syncBadge").textContent = statusText;
  document.getElementById("settingsLastSync").textContent = statusText;
  populateSelects();
  renderHome();
  renderAllRates(document.getElementById("ratesSearch").value);
  runConvert("quickAmount", "quickFrom", "quickTo", "quickResult");
  runConvert("convAmount", "convFrom", "convTo", "convOutputValue", "convOutputMeta");
}

async function bootstrap() {
  // Load cached rates immediately if present so UI is instant
  try {
    const cached = localStorage.getItem(CACHE_KEY);
    if (cached) {
      const parsed = JSON.parse(cached);
      if (Array.isArray(parsed) && parsed.length) {
        applyRatesAndRender(parsed, "Keshdan yuklandi, yangilanmoqda...");
      }
    }
  } catch {
    // ignore storage errors
  }

  try {
    const data = await apiGet("/api/miniapp/bootstrap");
    const health = data.health || {};
    const rates = data.rates || [];
    try {
      localStorage.setItem(CACHE_KEY, JSON.stringify(rates));
    } catch {
      // ignore storage errors
    }

    const syncText = health.last_sync
      ? `Yangilandi: ${new Date(health.last_sync.synced_at).toLocaleTimeString("uz-UZ")}`
      : "CBU rasmiy";

    if (tg && tg.initData) {
      try {
        const favs = await apiGet("/api/favorites", true, 1);
        state.favorites = new Set(favs.map((f) => f.currency_code));
      } catch {
        // ignore if unauthenticated
      }
    }

    applyRatesAndRender(rates, syncText);
    drawRateChart("homeMiniChart", normalizeHistoryPoints(data, "USD"), "USD");
  } catch (err) {
    // Fallback directly to CBU public JSON API if tunnel has a 502 hiccup
    try {
      const cbuRes = await fetch("https://cbu.uz/uz/arkhiv-kursov-valyut/json/");
      if (cbuRes.ok) {
        const raw = await cbuRes.json();
        const mapped = raw.map((item) => {
          const rate = parseFloat(item.Rate);
          const diff = parseFloat(item.Diff || "0");
          const prev = rate - diff;
          return {
            currency_code: item.Ccy,
            name_uz: item.CcyNm_UZ,
            name_ru: item.CcyNm_RU,
            name_en: item.CcyNm_EN,
            rate,
            nominal: parseInt(item.Nominal || "1", 10),
            diff,
            diff_percent: prev > 0 ? (diff / prev) * 100 : 0,
            rate_date: item.Date,
            source: "CBU",
          };
        });
        applyRatesAndRender(mapped, "CBU rasmiy (to'g'ridan-to'g'ri)");
        return;
      }
    } catch {
      // ignore fallback error
    }
    document.getElementById("syncBadge").textContent = state.rates.length
      ? "Oflayn kesh (server bilan aloqa kutilmoqda)"
      : `Xatolik: ${err.message}`;
  }
}

document.querySelectorAll("[data-nav]").forEach((btn) => {
  btn.addEventListener("click", () => switchView(btn.dataset.nav));
});

document.getElementById("refreshBtn").addEventListener("click", bootstrap);

document.getElementById("quickAmount").addEventListener("input", () =>
  runConvert("quickAmount", "quickFrom", "quickTo", "quickResult")
);
["quickFrom", "quickTo"].forEach((id) => {
  document.getElementById(id).addEventListener("change", () =>
    runConvert("quickAmount", "quickFrom", "quickTo", "quickResult")
  );
});

document.getElementById("quickSwap").addEventListener("click", () => {
  const f = document.getElementById("quickFrom");
  const t = document.getElementById("quickTo");
  [f.value, t.value] = [t.value, f.value];
  runConvert("quickAmount", "quickFrom", "quickTo", "quickResult");
});

document.getElementById("convAmount").addEventListener("input", () =>
  runConvert("convAmount", "convFrom", "convTo", "convOutputValue", "convOutputMeta")
);
["convFrom", "convTo"].forEach((id) => {
  document.getElementById(id).addEventListener("change", () =>
    runConvert("convAmount", "convFrom", "convTo", "convOutputValue", "convOutputMeta")
  );
});

document.getElementById("convSwapBtn").addEventListener("click", () => {
  const f = document.getElementById("convFrom");
  const t = document.getElementById("convTo");
  [f.value, t.value] = [t.value, f.value];
  runConvert("convAmount", "convFrom", "convTo", "convOutputValue", "convOutputMeta");
});

document.getElementById("ratesSearch").addEventListener("input", (e) => {
  renderAllRates(e.target.value);
});

document.getElementById("historyCcySelect").addEventListener("change", (e) => {
  loadHistory(e.target.value);
});

document.getElementById("chartCcySelect").addEventListener("change", (e) => {
  loadMainChart(e.target.value);
});

document.getElementById("settingDefaultCcy").addEventListener("change", async (e) => {
  if (!tg || !tg.initData) return;
  try {
    await apiPost("/api/settings", { default_currency: e.target.value });
  } catch {
    // ignore
  }
});

bootstrap();
