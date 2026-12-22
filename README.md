# Instagram Random

Instagram post yoki reel kommentlaridan g'olibni adolatli tanlaydigan Telegram bot va Mini App.

Foydalanuvchi havola qo'yadi, ilova postdan eng yangi 100 ta kommentni oladi (`MAX_COMMENTS`) va uch xil natija beradi: random g'olib, eng ko'p layk yig'gan komment, layk yig'magan kommentlar.

## Qanday ishlaydi

| Qism | Texnologiya |
|---|---|
| Backend | Python 3.12, FastAPI, aiogram 3 (webhook), SQLAlchemy 2 async, Alembic |
| Baza | PostgreSQL |
| Frontend | React, TypeScript, Vite, Tailwind, Framer Motion, React Three Fiber |
| Kommentlar | Apify: `luzivanlt/instagram-comments-scraper` |

Bitta Docker konteyner: FastAPI ham API, ham tayyor frontendni tarqatadi.

**Adolat:** g'olib serverda `secrets.SystemRandom` bilan tanlanadi. Har urinish raqamlanib bazaga yoziladi, uni o'chiradigan yoki o'zgartiradigan endpoint yo'q. Har natijaning ommaviy `/r/{id}` sahifasi bor va u jami urinishlar sonini ham ko'rsatadi.

## Lokal ishga tushirish

Kerak: Python 3.12, [uv](https://docs.astral.sh/uv/), Node 24, PostgreSQL.

```bash
cp .env.example .env          # DATABASE_URL, BOT_TOKEN va WEBHOOK_SECRET ni to'ldiring
uv sync
uv run alembic upgrade head
cd web && npm ci && npm run build && cd ..
uv run uvicorn app.main:app --reload
```

`PROVIDER=mock` bo'lsa Apify kerak emas va pul ketmaydi. Ilova faqat Telegram ichida ochiladi, shuning uchun brauzerda "Telegram ichida ochiladi" sahifasi chiqadi.

### Testlar

```bash
TEST_DATABASE_URL=postgresql://.../test_baza uv run pytest   # bazani tozalaydi, alohida baza bering
uv run ruff check .
cd web && npm run e2e                                        # E2E_DATABASE_URL ham alohida baza
```

## Sozlamalar

| O'zgaruvchi | Ma'nosi | Default |
|---|---|---|
| `BOT_TOKEN` | @BotFather bergan token | |
| `APIFY_TOKEN` | Apify → Settings → API & Integrations | |
| `APIFY_ACTOR` | Actor nomi | `luzivanlt/instagram-comments-scraper` |
| `DATABASE_URL` | PostgreSQL manzili (`postgresql://` bo'lsa ham bo'ladi) | |
| `WEBAPP_URL` | Ilovaning https manzili | |
| `WEBHOOK_SECRET` | Kamida 16 belgili tasodifiy qator | |
| `ADMIN_IDS` | Admin Telegram ID'lari, vergul bilan | |
| `PROVIDER` | `apify` yoki `mock` (mock production'da ishlamaydi) | `apify` |
| `MAX_COMMENTS` | Bitta postdan eng ko'p komment, 1-10000 | `100` |
| `DAILY_LIMIT_PER_USER` | Bir odamga kuniga tahlil | `5` |
| `DAILY_LIMIT_GLOBAL` | Hammaga kuniga tahlil | `100` |

Oxirgi uchta limitni admin panelida ham o'zgartirsa bo'ladi. Paneldagi qiymat env'dan ustun turadi.

## Xarajat

Apify narxi (2026-yil dekabr): 1000 komment taxminan $0.40, har run $0.001. Javob (reply) kommentlar olinmaydi va pul yechilmaydi.

| Misol | Taxminiy narx |
|---|---|
| 100 komment (default) | $0.04 |
| 1 000 komment | $0.40 |
| Kuniga 100 ta tahlil, har biri 100 komment (eng yomon holat) | $4.10 |

Eng yomon holat sizga katta bo'lsa, `DAILY_LIMIT_GLOBAL` yoki `MAX_COMMENTS` ni kamaytiring. Apify'da ham oylik limit qo'ying: Billing → Limits.

Tejash: bitta post natijasi 30 daqiqa qayta ishlatiladi, bir post uchun bir vaqtda bitta run ketadi, javob yo'qolsa ikkinchi pullik run ochilmaydi.

## Railway

1. Repo'dan servis va PostgreSQL qo'shing, `DATABASE_URL=${{Postgres.DATABASE_URL}}` qiling.
2. Domen yarating va `WEBAPP_URL` ga yozing, qolgan o'zgaruvchilarni kiriting.
3. Migratsiya, webhook va bot menyusi har deployda o'zi sozlanadi. Tekshirish: `/health`.

Servis sozlamasida healthcheck yo'li `/health` bo'lsin.

Replica bitta bo'lsin: ishlar shu jarayon ichida bajariladi. Server qayta ishga tushsa, chala ishlar Apify run ID orqali davom etadi.

## Ma'lumotlar

Kommentlar 7 kundan keyin o'chadi. Tanlov natijasi va g'olib qoladi. Instagram login, parol yoki cookie ishlatilmaydi.

Shriftlar: Unbounded, Onest, Noto Sans, Noto Color Emoji (SIL Open Font License).
