# Instagram Random

Instagram post yoki reel kommentlaridan g'olibni adolatli tanlaydigan Telegram bot va Mini App.

Foydalanuvchi havola qo'yadi, ilova postdan 1000 tagacha HAR XIL odamni yig'adi (`TARGET_USERS`) va uch xil natija beradi: random g'olib, eng ko'p layk yig'gan komment, layk yig'magan kommentlar.

## Qanday ishlaydi

| Qism | Texnologiya |
|---|---|
| Backend | Python 3.12, FastAPI, aiogram 3 (webhook), SQLAlchemy 2 async, Alembic |
| Baza | PostgreSQL |
| Frontend | React, TypeScript, Vite, Tailwind, Framer Motion, React Three Fiber |
| Kommentlar | Apify: `laptime/instagram-comments-scraper`, zaxira: `luzivanlt/instagram-comments-scraper` |

Bitta Docker konteyner: FastAPI ham API, ham tayyor frontendni tarqatadi.

**Yig'ish** (`app/services/collector.py`): bir necha kichik so'rov ketadi, ko'rilgan odamlar keyingisida `excludeUsernames` bilan chiqariladi, shuning uchun ko'p yozadiganlarga pul ketmaydi. Katta postda post davrining eskiroq bo'laklari ham parallel o'qiladi. 1000 odam, `MAX_PAID_COMMENTS` yoki 5 daqiqa: qaysi biri oldin kelsa, o'sha yerda to'xtaydi va ekranda haqiqiy son yoziladi.

Instagram kommentlarni faqat yangisidan eskisiga beradi. Juda faol postda (o'n minglab komment) eng eski kunlarga 5 daqiqada yetib bo'lmasligi mumkin.

**Adolat:** bir odam = bir imkoniyat (`ownerId` bo'yicha), buni o'chirib bo'lmaydi. G'olib serverda `secrets.SystemRandom` bilan tanlanadi. Har urinish raqamlanib bazaga yoziladi, uni o'chiradigan yoki o'zgartiradigan endpoint yo'q. Har natijaning ommaviy `/r/{id}` sahifasi bor va u jami urinishlar sonini ham ko'rsatadi.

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
| `APIFY_ACTOR` | Asosiy actor | `laptime/instagram-comments-scraper` |
| `APIFY_BACKUP_ACTOR` | Post layki va zaxira uchun | `luzivanlt/instagram-comments-scraper` |
| `DATABASE_URL` | PostgreSQL manzili (`postgresql://` bo'lsa ham bo'ladi) | |
| `WEBAPP_URL` | Ilovaning https manzili | |
| `WEBHOOK_SECRET` | Kamida 16 belgili tasodifiy qator | |
| `ADMIN_IDS` | Admin Telegram ID'lari, vergul bilan | |
| `PROVIDER` | `apify` yoki `mock` (mock production'da ishlamaydi) | `apify` |
| `TARGET_USERS` | Bitta tanlovga har xil odam, 1-10000 | `1000` |
| `MAX_PAID_COMMENTS` | Bitta tahlilda ko'pi bilan pullik komment, 1-10000 | `1500` |
| `DAILY_LIMIT_PER_USER` | Bir odamga kuniga tahlil | `5` |
| `DAILY_LIMIT_GLOBAL` | Hammaga kuniga tahlil | `10` |

Oxirgi to'rtta limitni admin panelida ham o'zgartirsa bo'ladi. Paneldagi qiymat env'dan ustun turadi.

## Xarajat

Apify narxi (2026-yil dekabr, bepul tarif): asosiy actor 1000 komment $0.25, o'qilib tashlangan komment bepul. Post layki uchun zaxira actor har tahlilda taxminan $0.0014.

| Misol | Taxminiy narx |
|---|---|
| Bitta tahlil, eng ko'pi (1500 komment) | $0.38 |
| Kuniga 10 ta tahlil (eng yomon holat) | $3.80 |

Bepul Apify hisobida oyiga $5 bor, ya'ni eng yomon holatda taxminan 13 ta to'liq tahlil. Kamaytirish uchun `MAX_PAID_COMMENTS` yoki `DAILY_LIMIT_GLOBAL` ni tushiring. Apify'da ham oylik limit qo'ying: Billing → Limits.

Tejash: bitta post natijasi 30 daqiqa qayta ishlatiladi, bir postni bir vaqtda ikki kishi so'rasa bitta yig'ish ketadi, javobi yo'qolgan so'rov ham budjetdan yechiladi.

## Railway

1. Repo'dan servis va PostgreSQL qo'shing, `DATABASE_URL=${{Postgres.DATABASE_URL}}` qiling.
2. Domen yarating va `WEBAPP_URL` ga yozing, qolgan o'zgaruvchilarni kiriting.
3. Migratsiya, webhook va bot menyusi har deployda o'zi sozlanadi. Tekshirish: `/health`.

Servis sozlamasida healthcheck yo'li `/health` bo'lsin.

Replica bitta bo'lsin: ishlar shu jarayon ichida bajariladi. Server qayta ishga tushsa, chala ishlar Apify run ID orqali davom etadi.

## Ma'lumotlar

Kommentlar 7 kundan keyin o'chadi. Tanlov natijasi va g'olib qoladi. Instagram login, parol yoki cookie ishlatilmaydi.

Shriftlar: Unbounded, Onest, Noto Sans, Noto Color Emoji (SIL Open Font License).
