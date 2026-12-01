# -*- coding: utf-8 -*-
"""ATRON extensions (v1.2.0) - hardening + pro features, loaded from bot.py with 2 lines:

    import atron_ext
    atron_ext.install(globals())

Adds: atomic JSON storage with .bak recovery, corrupt-file quarantine, encrypted panel
passwords, per-panel TLS verification, retrying panel API client, rotating logs,
daily local backups, update checker, /health /version /backup_now /star, and a
"Rate the project" button in the main menu that opens the GitHub repo.
"""
import base64, datetime, hashlib, io, json, logging, logging.handlers, os, shutil
import tempfile, threading, time, zipfile

VERSION = "1.2.0"
REPO_URL = "https://github.com/devsye/atron"
RELEASE_API = "https://api.github.com/repos/devsye/atron/releases/latest"
BACKUP_KEEP = 7
_BOOT = time.time()
log = logging.getLogger("atron")


# ---------------------------------------------------------------- logging
def setup_logging(data_dir):
    d = os.path.join(data_dir, "logs")
    os.makedirs(d, exist_ok=True)
    root = logging.getLogger()
    if any(getattr(h, "_atron", False) for h in root.handlers):
        return
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    fh = logging.handlers.RotatingFileHandler(os.path.join(d, "atron.log"), maxBytes=2_000_000,
                                              backupCount=3, encoding="utf-8")
    sh = logging.StreamHandler()
    for h in (fh, sh):
        h.setFormatter(fmt)
        h._atron = True
        root.addHandler(h)
    root.setLevel(os.environ.get("LOG_LEVEL", "INFO").upper())


# ---------------------------------------------------------------- secrets
_fernet_cache = {}


def _fernet(data_dir):
    if data_dir in _fernet_cache:
        return _fernet_cache[data_dir]
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        log.warning("cryptography is not installed; panel passwords stay in plain text")
        _fernet_cache[data_dir] = None
        return None
    env = os.environ.get("ATRON_SECRET", "").strip()
    if env:
        key = base64.urlsafe_b64encode(hashlib.sha256(env.encode()).digest())
    else:
        kf = os.path.join(data_dir, ".secret.key")
        if os.path.exists(kf):
            with open(kf, "rb") as f:
                key = f.read().strip()
        else:
            key = Fernet.generate_key()
            fd = os.open(kf, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(key)
    _fernet_cache[data_dir] = Fernet(key)
    return _fernet_cache[data_dir]


def encrypt_panels(panels, data_dir):
    f = _fernet(data_dir)
    if not f or not isinstance(panels, list):
        return panels
    out = []
    for p in panels:
        if isinstance(p, dict) and p.get("password"):
            p = dict(p)
            p["password_enc"] = f.encrypt(p.pop("password").encode()).decode()
        out.append(p)
    return out


def decrypt_panels(panels, data_dir):
    if not isinstance(panels, list):
        return panels
    out = []
    for p in panels:
        if isinstance(p, dict) and p.get("password_enc"):
            f = _fernet(data_dir)
            if not f:
                raise RuntimeError("panels.json is encrypted but 'cryptography' is not installed")
            p = dict(p)
            try:
                p["password"] = f.decrypt(p.pop("password_enc").encode()).decode()
            except Exception:
                raise RuntimeError("Cannot decrypt panel passwords: .secret.key / ATRON_SECRET changed or lost")
        out.append(p)
    return out


# ---------------------------------------------------------------- storage
def atomic_write(path, data):
    """Write JSON atomically; keep the previous version as <path>.bak; file mode 600."""
    d = os.path.dirname(os.path.abspath(path))
    if os.path.exists(path):
        try:
            shutil.copy2(path, path + ".bak")
        except OSError:
            log.exception("could not create backup of %s", path)
    fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def safe_read(path, default):
    """Read JSON; on corruption use .bak, else quarantine the bad file (never overwrite it)."""
    if not os.path.exists(path):
        return default
    for cand in (path, path + ".bak"):
        if not os.path.exists(cand):
            continue
        try:
            with open(cand, encoding="utf-8") as f:
                data = json.load(f)
            if cand != path:
                log.warning("%s was corrupt; recovered from backup", path)
            return data
        except Exception:
            log.exception("failed to read %s", cand)
    q = f"{path}.corrupt-{int(time.time())}"
    try:
        os.replace(path, q)
        log.error("quarantined unreadable file %s -> %s", path, q)
    except OSError:
        pass
    return default


# ---------------------------------------------------------------- backups
def make_backup(data_dir):
    bdir = os.path.join(data_dir, "backups")
    os.makedirs(bdir, exist_ok=True)
    name = datetime.datetime.now().strftime("atron-%Y%m%d-%H%M%S.zip")
    path = os.path.join(bdir, name)
    skip = {"backups", "logs", ".secret.key"}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for root, dirs, files in os.walk(data_dir):
            dirs[:] = [x for x in dirs if x not in skip]
            for fn in files:
                if fn.endswith((".tmp", ".bak")) or fn in skip:
                    continue
                full = os.path.join(root, fn)
                z.write(full, os.path.relpath(full, data_dir))
    os.chmod(path, 0o600)
    old = sorted(x for x in os.listdir(bdir) if x.startswith("atron-") and x.endswith(".zip"))
    for x in old[:-BACKUP_KEEP]:
        os.remove(os.path.join(bdir, x))
    return path


def newer_version(latest, current=VERSION):
    def p(v):
        return tuple(int(x) for x in v.lstrip("vV").split(".")[:3] if x.isdigit())
    try:
        return p(latest) > p(current)
    except Exception:
        return False


# ---------------------------------------------------------------- install
def install(g):
    """Patch the running bot module (pass globals() from bot.py)."""
    import requests
    from requests.adapters import HTTPAdapter
    from telebot import types

    data_dir, DB, lock = g["DATA_DIR"], g["DB"], g["lock"]
    bot, OWNER = g["bot"], g["OWNER"]
    setup_logging(data_dir)
    g["__version__"] = VERSION
    log.info("ATRON %s starting", VERSION)

    # --- storage (atomic, recoverable, encrypted passwords)
    def _read(path, default):
        with lock:
            data = safe_read(path, default)
            return decrypt_panels(data, data_dir) if path == DB else data

    def _write(path, data):
        with lock:
            atomic_write(path, encrypt_panels(data, data_dir) if path == DB else data)

    g["_read"], g["_write"] = _read, _write
    try:  # one-time migration of existing plain-text passwords
        panels = _read(DB, [])
        if panels:
            _write(DB, panels)
    except Exception:
        log.exception("panel migration failed")

    # --- panel API client: pooled, retrying, per-panel TLS verification
    sess = requests.Session()
    sess.mount("https://", HTTPAdapter(pool_maxsize=20))
    sess.mount("http://", HTTPAdapter(pool_maxsize=20))
    tokens = g["tokens"]

    def _verify(p):
        v = p.get("verify_tls")
        if v is None:
            v = os.environ.get("ATRON_VERIFY_TLS", "0").lower() in ("1", "true", "yes")
        return bool(v)

    def login(p):
        r = sess.post(p["url"] + "/api/admin/token",
                      data={"username": p["username"], "password": p["password"]},
                      timeout=20, verify=_verify(p))
        r.raise_for_status()
        t = r.json()["access_token"]
        tokens[p["id"]] = t
        return t

    def req(p, method, path, params=None, body=None):
        last = None
        for attempt in range(3):
            try:
                t = tokens.get(p["id"]) or login(p)
                r = sess.request(method, p["url"] + path, params=params, json=body, timeout=40,
                                 verify=_verify(p), headers={"Authorization": "Bearer " + t})
            except (requests.ConnectionError, requests.Timeout) as e:
                last = e
                time.sleep(1.5 * (attempt + 1))
                continue
            if r.status_code == 401:
                tokens.pop(p["id"], None)
                last = RuntimeError("401: unauthorized")
                continue
            if r.status_code in (502, 503, 504) and method == "GET":
                last = RuntimeError(f"{r.status_code}: {r.text[:120]}")
                time.sleep(1.5 * (attempt + 1))
                continue
            if r.status_code >= 400:
                raise RuntimeError(f"{r.status_code}: {r.text[:250]}")
            try:
                return r.json()
            except Exception:
                return {}
        raise RuntimeError(f"panel unreachable: {last}")

    g["login"], g["req"] = login, req

    # --- translations for new strings
    g["EN_PAIRS"] += [
        ("⭐ امتیاز به پروژه", "⭐ Rate the project"),
        ("🩺 وضعیت ربات", "🩺 Bot health"),
    ]
    g["_build_tr"]()

    def star_markup():
        kb = types.InlineKeyboardMarkup()
        kb.add(g["BM"]("⭐ امتیاز به پروژه", url=REPO_URL))
        return kb

    # --- main menu: append the "Rate the project" button (opens the GitHub page)
    def _has_star(kb):
        return any(getattr(b, "url", None) == REPO_URL for row in kb.keyboard for b in row)

    def _wrap(name):
        orig = getattr(bot, name)

        def w(*a, **k):
            kb = k.get("reply_markup")
            text = k.get("text") if isinstance(k.get("text"), str) else None
            if text is None:
                idx = 0 if name == "edit_message_text" else 1
                text = a[idx] if len(a) > idx and isinstance(a[idx], str) else ""
            if isinstance(kb, types.InlineKeyboardMarkup) and text.startswith("🏠 <b>ATRON") and not _has_star(kb):
                kb.add(g["BM"]("⭐ امتیاز به پروژه", url=REPO_URL))
            return orig(*a, **k)
        setattr(bot, name, w)

    _wrap("send_message")
    _wrap("edit_message_text")

    # --- commands (owner only)
    def owner(m):
        return m.from_user and m.from_user.id == OWNER

    @bot.message_handler(commands=["star", "rate"], func=owner)
    def _star(m):
        bot.send_message(m.chat.id, "⭐ اگه ATRON به دردت خورد، یه ستاره بهش بده:", reply_markup=star_markup())

    @bot.message_handler(commands=["version"], func=owner)
    def _ver(m):
        bot.send_message(m.chat.id, f"ATRON <b>v{VERSION}</b>\n{REPO_URL}")

    @bot.message_handler(commands=["health"], func=owner)
    def _health(m):
        up = str(datetime.timedelta(seconds=int(time.time() - _BOOT)))
        lines = [f"🩺 <b>ATRON v{VERSION}</b> — uptime <code>{up}</code>"]
        for p in g["load"]():
            t0 = time.time()
            try:
                req(p, "GET", "/api/admin")
                lines.append(f"✅ <code>{g['esc'](g['host'](p))}</code> — {int((time.time() - t0) * 1000)} ms")
            except Exception as e:
                lines.append(f"❌ <code>{g['esc'](g['host'](p))}</code> — {g['esc'](str(e)[:80])}")
        bot.send_message(m.chat.id, "\n".join(lines))

    @bot.message_handler(commands=["backup_now"], func=owner)
    def _bk(m):
        try:
            path = make_backup(data_dir)
            with open(path, "rb") as f:
                bot.send_document(m.chat.id, f, caption="📦 ATRON backup\n🔒 keep it private")
        except Exception as e:
            log.exception("backup failed")
            bot.send_message(m.chat.id, f"❌ backup failed: <code>{g['esc'](e)}</code>")

    # --- background jobs: daily local backup + weekly update check
    def _daily_backup():
        while True:
            time.sleep(24 * 3600)
            try:
                log.info("auto-backup: %s", make_backup(data_dir))
            except Exception:
                log.exception("auto-backup failed")

    def _update_check():
        time.sleep(60)
        while True:
            try:
                r = requests.get(RELEASE_API, timeout=15, headers={"Accept": "application/vnd.github+json"})
                if r.status_code == 200:
                    tag = r.json().get("tag_name", "")
                    s = g["settings"]()
                    if newer_version(tag) and s.get("notified_tag") != tag:
                        bot.send_message(OWNER, f"🆕 ATRON <b>{g['esc'](tag)}</b> منتشر شد.\n{REPO_URL}/releases")
                        s["notified_tag"] = tag
                        g["_write"](g["SETF"], s)
            except Exception:
                log.debug("update check failed", exc_info=True)
            time.sleep(7 * 24 * 3600)

    for fn in (_daily_backup, _update_check):
        threading.Thread(target=fn, daemon=True, name=fn.__name__).start()
