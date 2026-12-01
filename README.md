<h1 align="center">ATRON · آترون</h1>

<p align="center">
  Self-hosted Telegram control plane for <b>PasarGuard</b> panels
</p>

<p align="center">
  <a href="https://github.com/devsye/atron/actions/workflows/ci.yml"><img src="https://github.com/devsye/atron/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green.svg" alt="MIT"></a>
  <a href="https://github.com/devsye/atron/releases"><img src="https://img.shields.io/github/v/release/devsye/atron" alt="Release"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue.svg" alt="Python 3.10+">
  <a href="https://github.com/devsye/atron/stargazers"><img src="https://img.shields.io/github/stars/devsye/atron?style=social" alt="Stars"></a>
</p>

<p align="center"><a href="#english">English</a> · <a href="#فارسی">فارسی</a></p>

---

## English

ATRON is a single-process, single-owner Telegram bot that operates one or many [PasarGuard](https://github.com/PasarGuard) panels through their REST API. It targets operators who want day-to-day panel administration, reporting and safe bulk operations from a chat, without exposing an extra web UI.

### Highlights

- **Multi-panel:** register any number of panels; every operation is scoped per panel.
- **User lifecycle:** create, search, extend, add data, reset usage, revoke subscription, notes, group changes, delete.
- **Bulk operations** over server-side filters (expired, limited, near-limit, expiring, unused, inactive) with an explicit confirmation step.
- **Trash:** deletions are snapshotted locally first and restorable for 7 days.
- **Migration:** subscription-link import (single/bulk) and panel-to-panel transfer (users, groups, templates) with duplicate policy, dry-run mode, history and rollback.
- **Reporting:** usage trend, top consumers, status/expiry/activity breakdowns, sales vs. remaining volume; rendered as a dashboard image or chart gallery (matplotlib optional; text fallback).
- **Monitoring:** 30-minute alert loop for near-limit/near-expiry users and panel outages; forum-topic report hub for reports, backups, alerts and an operations audit log.
- **Bilingual UI** (fa/en) switchable at runtime.

### Architecture

| Concern | Implementation |
|---|---|
| Runtime | Python 3.10+, `pyTelegramBotAPI` with 8 worker threads |
| Panel client | `requests` session, JWT cached per panel, re-auth on `401`, retry/backoff on connection errors and `502/503/504` (GET) |
| Pagination | `/api/users` fetched in pages of 500 with a 20 s in-memory cache |
| Persistence | JSON files under `DATA_DIR` (no database), guarded by a process-wide lock |
| Auth | Single owner: only `ADMIN_ID` is served, everyone else is ignored |
| Extensions | `atron_ext.py` is attached at startup via `atron_ext.install(globals())` |

Data layout (`DATA_DIR`, default `./data`):

| Path | Content |
|---|---|
| `panels.json` | Registered panels; passwords stored encrypted (`password_enc`) |
| `settings.json` | Language, alert and hub settings |
| `trash.json` | Deleted-user snapshots (7-day retention) |
| `backups/` | Rolling local backups (last 7) |
| `logs/atron.log` | Rotating log (2 MB × 3) |
| `.secret.key` | Fernet key, mode `600` (unless `ATRON_SECRET` is set) |

### Quick start

You need a bot token from [@BotFather](https://t.me/BotFather), your numeric Telegram ID (e.g. from [@userinfobot](https://t.me/userinfobot)), and a host that can reach both Telegram and your panels.

**systemd (recommended)**
```bash
git clone https://github.com/devsye/atron.git && cd atron
sudo bash install.sh            # prompts for BOT_TOKEN / ADMIN_ID, installs to /opt/atron
journalctl -u atron -f
sudo bash scripts/update.sh     # after git pull
```

**Docker**
```bash
cp .env.example .env && $EDITOR .env
docker compose up -d --build
docker compose logs -f
```

**Termux (testing only)**
```bash
pkg install python-cryptography
bash scripts/termux-install.sh
```

### Configuration

Set via environment or `.env`.

| Variable | Default | Description |
|---|---|---|
| `BOT_TOKEN` | — | Bot token (required) |
| `ADMIN_ID` | — | Numeric Telegram ID of the owner (required) |
| `DATA_DIR` | `./data` | Runtime data directory |
| `CHART_LANG` | `en` | Chart label language: `en` / `fa` |
| `ATRON_VERIFY_TLS` | `0` | `1` verifies panel TLS certificates; a per-panel `verify_tls` overrides it |
| `ATRON_SECRET` | — | Passphrase used to derive the encryption key; if unset, `data/.secret.key` is generated |
| `LOG_LEVEL` | `INFO` | Python logging level |

### Commands

| Command | Description |
|---|---|
| `/start` | Main menu |
| `/cancel` | Abort the current interactive step |
| `/health` | Uptime, per-panel reachability and latency |
| `/version` | Running version |
| `/backup_now` | Build and send a backup archive |
| `/star` | Open the project page on GitHub |

### Security model

- **Access control:** owner-only by Telegram user ID. Treat the bot token as a credential.
- **At rest:** panel passwords are encrypted with Fernet. The key lives next to the data by default, so this protects against leaked or backed-up `panels.json`, not against a compromised host. For stronger separation, provide `ATRON_SECRET` through the environment or a secret manager.
- **Key custody:** back up `.secret.key` / `ATRON_SECRET` separately from `data/`. Without it, stored passwords are unrecoverable.
- **In transit:** TLS verification is off by default to support self-signed panels. Enable `ATRON_VERIFY_TLS=1` (or `verify_tls` per panel) whenever a valid certificate is available.
- **Least privilege:** register a limited panel admin, not the sudo admin.
- **Integrity:** JSON writes are atomic (`tmp` → `fsync` → `rename`) with a `.bak` copy; unreadable files are recovered from `.bak` or quarantined as `*.corrupt-<ts>`, never overwritten with empty state.
- **Hygiene:** data files are created with mode `600`; CI fails if a Telegram token pattern is committed.
- **Reporting:** see [SECURITY.md](SECURITY.md).

### Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

CI runs on Python 3.10–3.12: syntax check, `ruff` (pyflakes rules), unit tests, shell script checks, Docker build and a secret scan. See [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md).

### Limitations

- Single process and single owner; no multi-admin RBAC.
- File-based storage is designed for tens of panels, not high write concurrency.
- Panel credentials are held in memory while the process runs.

### License

MIT © SYE — see [LICENSE](LICENSE). If ATRON is useful to you, a ⭐ helps others find it.

---

## فارسی

ATRON یک ربات تلگرام تک‌پردازه و تک‌مالک است که یک یا چند پنل [PasarGuard](https://github.com/PasarGuard) را از طریق REST API مدیریت می‌کند. هدفش مدیریت روزمره، گزارش‌گیری و عملیات گروهی امن از داخل چت است، بدون نیاز به رابط وب اضافه.

### قابلیت‌ها

- **چندپنلی:** هر تعداد پنل؛ همه‌ی عملیات به‌ازای هر پنل جداست.
- **چرخه‌ی عمر کاربر:** ساخت، جستجو، تمدید، افزودن حجم، ریست مصرف، ریوک ساب، یادداشت، تغییر گروه و حذف.
- **عملیات گروهی** روی فیلترها (منقضی، حجم‌تمام، نزدیک اتمام، نزدیک انقضا، بدون مصرف، بی‌فعالیت) همراه با تأیید صریح.
- **سطل زباله:** هر حذف قبلش اسنپ‌شات می‌شود و تا ۷ روز قابل بازیابی است.
- **مهاجرت:** با لینک سابسکریپشن (تکی/گروهی) یا پنل به پنل (کاربر، گروه، تمپلیت) با سیاست تکراری‌ها، حالت آزمایشی، تاریخچه و بازگردانی.
- **گزارش:** روند مصرف، پرمصرف‌ها، توزیع وضعیت/انقضا/فعالیت و فروش در برابر مانده؛ به‌صورت داشبورد تصویری یا گالری نمودار (matplotlib اختیاری است؛ بدون آن خروجی متنی).
- **پایش:** حلقه‌ی هشدار هر ۳۰ دقیقه و گروه گزارش با Forum Topics برای گزارش‌ها، بکاپ‌ها، هشدارها و لاگ عملیات.
- **رابط دو‌زبانه** (فارسی/انگلیسی) با تغییر در زمان اجرا.

### معماری

| بخش | پیاده‌سازی |
|---|---|
| اجرا | Python 3.10+ و `pyTelegramBotAPI` با ۸ thread |
| کلاینت پنل | session مشترک `requests`، کش JWT برای هر پنل، ورود مجدد روی `401` و retry روی خطای شبکه و `502/503/504` |
| صفحه‌بندی | دریافت `/api/users` در صفحات ۵۰۰تایی با کش ۲۰ ثانیه‌ای |
| ذخیره‌سازی | فایل‌های JSON در `DATA_DIR` با قفل سراسری (بدون دیتابیس) |
| دسترسی | فقط `ADMIN_ID` پاسخ می‌گیرد |
| افزونه‌ها | `atron_ext.py` هنگام شروع با `atron_ext.install(globals())` متصل می‌شود |

ساختار داده‌ها در `DATA_DIR`:
`panels.json` (پنل‌ها با پسورد رمزنگاری‌شده) · `settings.json` · `trash.json` · `backups/` (۷ بکاپ آخر) · `logs/atron.log` · `.secret.key` (کلید Fernet با دسترسی `600`)

### راه‌اندازی سریع

به توکن از [@BotFather](https://t.me/BotFather)، آیدی عددی تلگرام خودتان و سروری که به تلگرام و پنل‌ها دسترسی دارد نیاز دارید.

```bash
git clone https://github.com/devsye/atron.git && cd atron
sudo bash install.sh                 # systemd (پیشنهادی)
# یا
cp .env.example .env && $EDITOR .env && docker compose up -d --build
```
برای Termux (فقط تست): `pkg install python-cryptography && bash scripts/termux-install.sh`

### پیکربندی

| متغیر | پیش‌فرض | توضیح |
|---|---|---|
| `BOT_TOKEN` | — | توکن ربات (الزامی) |
| `ADMIN_ID` | — | آیدی عددی مالک (الزامی) |
| `DATA_DIR` | `./data` | مسیر داده‌ها |
| `CHART_LANG` | `en` | زبان نمودارها: `en` / `fa` |
| `ATRON_VERIFY_TLS` | `0` | `1` یعنی تأیید گواهی TLS؛ مقدار `verify_tls` هر پنل اولویت دارد |
| `ATRON_SECRET` | — | عبارت مشتق‌کننده‌ی کلید رمزنگاری؛ در غیر این صورت `data/.secret.key` ساخته می‌شود |
| `LOG_LEVEL` | `INFO` | سطح لاگ |

دستورها: `/start` · `/cancel` · `/health` · `/version` · `/backup_now` · `/star`

### مدل امنیتی

- **کنترل دسترسی:** فقط مالک بر اساس user ID تلگرام. توکن ربات را مثل credential نگه دارید.
- **در حالت ذخیره:** پسورد پنل‌ها با Fernet رمز می‌شود. کلید به‌طور پیش‌فرض کنار داده‌هاست؛ پس این مکانیزم از نشت فایل `panels.json` محافظت می‌کند، نه از نفوذ به خود سرور. برای جداسازی قوی‌تر، `ATRON_SECRET` را از طریق environment یا secret manager بدهید.
- **نگهداری کلید:** `.secret.key` یا `ATRON_SECRET` را جدا از `data/` بکاپ بگیرید؛ بدون آن پسوردها قابل بازیابی نیستند.
- **در مسیر شبکه:** تأیید TLS به‌طور پیش‌فرض خاموش است تا پنل‌های self-signed کار کنند. اگر گواهی معتبر دارید `ATRON_VERIFY_TLS=1` بگذارید.
- **حداقل دسترسی:** در ربات از ادمین محدود پنل استفاده کنید، نه sudo-admin.
- **یکپارچگی داده:** نوشتن JSON اتمیک است (`tmp` ← `fsync` ← `rename`) با نسخه‌ی `.bak`؛ فایل ناخوانا از `.bak` بازیابی یا به `*.corrupt-<ts>` منتقل می‌شود و هرگز با داده‌ی خالی بازنویسی نمی‌شود.
- **گزارش آسیب‌پذیری:** [SECURITY.md](SECURITY.md)

### توسعه

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
```
CI روی Python 3.10 تا 3.12 اجرا می‌شود: بررسی syntax، `ruff`، تست واحد، بررسی اسکریپت‌های shell، بیلد Docker و اسکن توکن. راهنما: [CONTRIBUTING.md](CONTRIBUTING.md) · تغییرات: [CHANGELOG.md](CHANGELOG.md)

### محدودیت‌ها

- تک‌پردازه و تک‌مالک؛ بدون RBAC چندادمینه.
- ذخیره‌سازی فایلی برای ده‌ها پنل مناسب است، نه همزمانی بالای نوشتن.
- اطلاعات ورود پنل‌ها تا زمان اجرای پروسه در حافظه نگه داشته می‌شود.

### لایسنس

MIT © SYE — [LICENSE](LICENSE). اگر ATRON به کارتان آمد، یک ⭐ به دیده شدنش کمک می‌کند.
