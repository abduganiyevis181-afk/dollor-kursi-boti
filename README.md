# UZCURRENCY — Professional Telegram Currency Platform

O‘zbekiston foydalanuvchilari uchun O‘zbekiston Respublikasi Markaziy bankining rasmiy JSON API (`cbu.uz`) asosida ishlovchi ko‘p valyutali Telegram Bot, Telegram Mini App, FastAPI Backend va Admin boshqaruv tizimi.

## Imkoniyatlar
- **Avtomatik CBU sinxronizatsiyasi:** Har 20 daqiqada (`SYNC_INTERVAL_MINUTES`) Markaziy bank API tekshiriladi, faqat haqiqiy o‘zgarish bo‘lgandagina tarix (`rate_history`) va kurs yangilanadi. API uzilsa oxirgi saqlangan kurs ishlayveradi.
- **Ko‘p valyutali konvertor:** Istalgan valyutadan istalgan valyutaga (`USD → UZS`, `EUR → USD`, `RUB → KZT` va h.k.) UZS oraliq formulasi bilan hisoblash.
- **Telegram Bot (`aiogram 3.x`):** Konvertor (swap tugmasi bilan), bugungi kurslar, grafiklar, sevimli valyutalar, kurs bildirishnomalari (oshsa/pasaysa avtomatik xabar), `/start`, `/help`, `/rates`, `/convert`, `/favorites`, `/settings`, `/admin`.
- **AI valyuta yordamchisi:** oddiy tilda yozilgan so'rovni tushunib, mavjud rasmiy kurs bazasi bilan aniq konvertatsiya qiladi. Umumiy savollarga OpenAI javoblari uchun `OPENAI_API_KEY` ixtiyoriy.
- **Telegram Mini App:** Premium dark-navy fintech interfeys, 7 ta bo‘lim, Chart.js grafiklari, `initData` HMAC-SHA256 server tekshiruvi.
- **Admin Panel (`/admin` va `/api/admin/*`):** Foydalanuvchilar statistikasi, bloklash, alohida `MANUAL OVERRIDE` (rasmiy kursga aralashmasdan), loglar, broadcast.

## Loyiha tuzilishi
- `config.py` — `.env` sozlamalari
- `database/` — SQLAlchemy modellari (8 ta jadval) va SQLite sessiyasi
- `services/` — CBU/Secondary providerlar, konvertatsiya, bildirishnomalar, HMAC `initData` tekshiruvi, APScheduler
- `backend/` — FastAPI ilovasi, Swagger (`/docs`), REST endpointlar
- `admin/` — Himoyalangan Admin API va web boshqaruv paneli (`/admin`)
- `bot/` — `aiogram 3.x` handlerlar va klaviaturalar
- `miniapp/` — HTML5/CSS3/JS Telegram Mini App (`/miniapp/`)
- `tests/` — `pytest` test to‘plami

## O‘rnatish va ishga tushirish (Windows)

1. `.env.example` dan `.env` yarating va qiymatlarni to‘ldiring:
   ```env
   BOT_TOKEN=123456:ABC...
   ADMIN_IDS=123456789
   DATABASE_URL=sqlite:///./currency.db
   MINI_APP_URL=https://valyuta1-ochre.vercel.app/
   CBU_API_URL=https://cbu.uz/uz/arkhiv-kursov-valyut/json/
   SECONDARY_API_KEY=
   ADMIN_API_KEY=your-strong-admin-key
   OPENAI_API_KEY=your-openai-api-key
   AI_MODEL=gpt-4o-mini
   ```
   `OPENAI_API_KEY` bo'sh qolsa ham `100 dollar qancha?`, valyuta kursi va boshqa konvertatsiya so'rovlari ishlaydi. AI orqali erkin savol-javobni yoqish uchun kalitni `.env` fayliga qo'shib botni qayta ishga tushiring.
2. Ishga tushirish:
   ```bat
   start.bat
   ```
   yoki:
   ```powershell
   .venv\Scripts\python.exe main.py
   ```
3. Havolalar:
   - Swagger API hujjatlari: `http://localhost:8000/docs`
   - Telegram Mini App (lokal ko‘rish): `http://localhost:8000/miniapp/`
   - Admin Panel: `http://localhost:8000/admin`

## Mini App uchun HTTPS (Lokal test va Production)
Telegram Mini App tugmasi (`web_app`) faqat **HTTPS** manzilni qabul qiladi:
- **Lokal test uchun:** `ngrok http 8000` yoki `cloudflared tunnel --url http://localhost:8000` ishga tushirib, olingan `https://.../miniapp/` manzilini `.env` dagi `MINI_APP_URL` ga yozing.
- **Production uchun:** Nginx/Caddy reverse proxy + Let's Encrypt SSL sertifikati bilan `uvicorn` / `main.py` ni `systemd` orqali ishga tushiring.

## Production hosting va 24/7 ishlash
- Vercel `miniapp/` papkasini statik sayt qilib beradi. Ishlayotgan manzil `https://valyuta1-ochre.vercel.app/`; botdagi `MINI_APP_URL` shu HTTPS manzilga o'rnatiladi.
- `vercel.json` CBU API so'rovlarini `/api/cbu` serverless funksiyasiga yo'naltiradi.
- Render'dagi `python main.py` FastAPI va Telegram botni bitta doimiy jarayonda ishga tushiradi. Server Render bergan `PORT` qiymatida tinglaydi.
- Render Free web service 15 daqiqa kiruvchi HTTP/WebSocket so'rovisiz qolsa uxlaydi. Telegram polling so'rovlari serverdan tashqariga ketgani uchun bu botni uyg'oq ushlab turmaydi. Botni 24/7 ishlatish uchun Render Dashboard'da doimiy ishlaydigan pullik web service rejasini tanlang; amaldagi reja va hisob-kitobni Dashboard'dan tekshiring.

## Cloudflare Workers deploy

Loyiha ildizida `wrangler.jsonc` mavjud. Cloudflare Workers & Pages build sozlamalarida root katalogni loyiha ildizida qoldiring, build commandni bo'sh qiling va deploy command sifatida `npx wrangler deploy` kiriting. Deploy qilingan Worker Mini App fayllarini domen ildizida (`/`) beradi.

FastAPI, Telegram bot, scheduler va SQLite Cloudflare Worker ichida ishlamaydi; backendni `render.yaml` orqali alohida deploy qiling. To'liq API, admin panel, sevimlilar va tarix ishlashi uchun `wrangler.jsonc` ichidagi `API_ORIGIN` qiymatini backendning HTTPS originiga (masalan, `https://your-service.onrender.com`) almashtirib qayta deploy qiling. `API_ORIGIN` bo'sh qolsa, kurslar CBU'dan to'g'ridan-to'g'ri yuklanadi, lekin backend talab qiladigan imkoniyatlar ishlamaydi. Telegram bot sozlamasidagi `MINI_APP_URL` qiymatini Cloudflare domeningizning ildiz manziliga qo'ying, masalan `https://uzcurrency.<account>.workers.dev/`.

## Testlarni ishga tushirish
```powershell
.venv\Scripts\pytest.exe -v
```
"# dollor-kursi-boti" 
