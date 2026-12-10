"""Shared pieces for Coach: paths, settings, database, phone pushes and market time."""
import json
import os
import sqlite3
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

os.umask(0o007)  # files are shared with the coachdata group (bot + web), never with others

ET = ZoneInfo("America/New_York")
HOME = Path(os.environ.get("COACH_HOME", "/var/lib/coach"))
DATA = HOME / "data"
SECRET = HOME / "secret"
DB_PATH = DATA / "coach.db"

# Paper lane (teaching): the original watchlist, any price.
PAPER_WATCHLIST = ["SPY", "QQQ", "AAPL", "NVDA", "TSLA", "AMD", "MSFT", "META", "AMZN"]
# Real lane (Coach): liquid names; anything over MAX_REAL_PRICE is skipped at scan time.
REAL_WATCHLIST = ["SOFI", "F", "BAC", "T", "PFE", "AAL", "RIVN", "NIO", "SNAP"]  # INTC dropped 2026-12-01 ($61)
MAX_REAL_PRICE = 50.0

DEFAULTS = {
    "budget": 100.0,           # Coach's starting capital, changed from the app
    "paper_balance": 200000.0, # thinkorswim paperMoney balance
    "paper_risk_pct": 1.0,     # paper trades risk this % of the paper balance
    "paused": False,           # pause button in the app: no new real proposals
    "app_url": "",             # https://coach.<tailnet>.ts.net, set at install
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS proposals(
  id INTEGER PRIMARY KEY, lane TEXT NOT NULL, day TEXT NOT NULL, symbol TEXT NOT NULL,
  created REAL NOT NULL, bar_ts REAL, entry REAL, stop REAL, target REAL,
  range_hi REAL, range_lo REAL, vwap REAL, vol_ratio REAL, shares INTEGER, why TEXT,
  status TEXT NOT NULL, decided REAL, order_id TEXT, fill_price REAL, fill_ts REAL,
  exit_price REAL, exit_ts REAL, exit_reason TEXT, pnl REAL, outcome TEXT, r_mult REAL);
CREATE INDEX IF NOT EXISTS proposals_day ON proposals(day, lane);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, ts REAL NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS days(day TEXT PRIMARY KEY, summary TEXT, lesson TEXT);
CREATE TABLE IF NOT EXISTS devices(token_hash TEXT PRIMARY KEY, name TEXT, created REAL, last_seen REAL);
CREATE TABLE IF NOT EXISTS pair_codes(code_hash TEXT PRIMARY KEY, name TEXT, expires REAL);
"""


def connect():
    """Opens the shared SQLite database (WAL mode) and makes sure the tables exist."""
    db = sqlite3.connect(DB_PATH, timeout=15, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA busy_timeout=15000")
    db.executescript(SCHEMA)
    return db


def kv_get(db, key, default=None):
    """Returns a stored setting/value, falling back to DEFAULTS then default."""
    row = db.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    if row is None:
        return DEFAULTS.get(key, default)
    return json.loads(row["value"])


def kv_set(db, key, value):
    """Stores a setting/value as JSON."""
    db.execute("INSERT INTO kv(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (key, json.dumps(value)))


def log_event(db, kind, text):
    """Adds a line to Coach's history log (shown in the app)."""
    db.execute("INSERT INTO events(ts, kind, text) VALUES(?, ?, ?)", (time.time(), kind, text[:1000]))


def read_env(path):
    """Reads KEY=value lines from a file into a dict."""
    out = {}
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"')
    return out


def now_et():
    """The current time in New York (market time)."""
    return datetime.now(ET)


def today_et():
    """Today's date in New York as YYYY-MM-DD."""
    return now_et().strftime("%Y-%m-%d")


def nudge(env):
    """Content-free notice through public ntfy.sh, which reaches the phone when it can't reach home.

    Says only that Coach needs attention: no stock, price, amount or address ever leaves the house.
    """
    if not env.get("NTFY_PUBLIC_URL"):
        return
    req = urllib.request.Request(env["NTFY_PUBLIC_URL"], data=b"Turn on Tailscale and open the Coach app.",
                                 headers={"Title": "Coach needs you", "Priority": "4", "Tags": "bell"})
    try:
        urllib.request.urlopen(req, timeout=15).close()
    except OSError:
        pass


def push(title, message, priority=3, tags=None, click=None):
    """Sends a phone notification through the self-hosted ntfy (topic coach). Returns True on success.

    Priority 4 and up (things the user must act on) also sends the content-free nudge.
    """
    env = read_env(SECRET / "ntfy.env")
    if priority >= 4:
        nudge(env)
    body = {"topic": env["NTFY_TOPIC"], "title": title[:250], "message": message[:3500], "priority": priority}
    if tags:
        body["tags"] = tags
    if click:
        body["click"] = click
        body["actions"] = [{"action": "view", "label": "Open Coach", "url": click}]
    req = urllib.request.Request(env["NTFY_URL"], data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {env['NTFY_TOKEN']}",
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status == 200
    except OSError:
        return False


def money(x):
    """Formats a dollar amount like $1,234.56 or -$3.20."""
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"
