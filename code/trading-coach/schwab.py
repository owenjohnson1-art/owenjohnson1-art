"""Schwab API client for Coach (stdlib only).

Keys:   secret/schwab.env (SCHWAB_APP_KEY, SCHWAB_APP_SECRET)
Tokens: secret/token.json (mode 600). The refresh token lasts 7 days; then `coach login` again.
Never prints keys or tokens.
"""
import base64
import fcntl
import gzip
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from common import SECRET, read_env

API = "https://api.schwabapi.com"
CALLBACK = "https://127.0.0.1:8182"
TOKEN_FILE = SECRET / "token.json"
LOCK = SECRET / "token.lock"
REFRESH_LIFE = 7 * 86400


class SchwabError(Exception):
    """An API call failed; .status holds the HTTP status (0 = network)."""

    def __init__(self, status, text):
        super().__init__(f"Schwab {status}: {text[:300]}")
        self.status = status


def _error_text(e):
    """The body of a failed reply as text (Schwab gzips some errors)."""
    raw = e.read()
    try:
        raw = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
    except (OSError, EOFError):
        pass
    return raw.decode(errors="replace")


def _keys():
    """Loads the app key and secret."""
    env = read_env(SECRET / "schwab.env")
    return env["SCHWAB_APP_KEY"], env["SCHWAB_APP_SECRET"]


def _token_call(form):
    """POSTs to the token endpoint and returns the JSON reply."""
    app_id, app_pw = _keys()
    auth = base64.b64encode(f"{app_id}:{app_pw}".encode()).decode()
    req = urllib.request.Request(f"{API}/v1/oauth/token", data=urllib.parse.urlencode(form).encode(),
                                 headers={"Authorization": f"Basic {auth}",
                                          "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise SchwabError(e.code, _error_text(e)) from None
    except OSError as e:
        raise SchwabError(0, str(e)) from None


def _save(tok, refresh_obtained):
    """Writes the token file (owner-only) with timestamps."""
    tok["access_obtained"] = time.time()
    tok["refresh_obtained"] = refresh_obtained
    tmp = TOKEN_FILE.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(tok, f)
    os.replace(tmp, TOKEN_FILE)


def login_url():
    """The Schwab page the user opens to log in."""
    key, _ = _keys()
    return f"{API}/v1/oauth/authorize?client_id={key}&redirect_uri={urllib.parse.quote(CALLBACK, safe='')}"


def finish_login(redirected_url):
    """Swaps the code in the address Schwab redirected to for tokens, and saves them."""
    code = urllib.parse.parse_qs(urllib.parse.urlparse(redirected_url.strip()).query).get("code", [""])[0]
    if not code:
        raise SchwabError(0, "no code in that address")
    tok = _token_call({"grant_type": "authorization_code", "code": code, "redirect_uri": CALLBACK})
    _save(tok, time.time())


def login_days_left():
    """Days until the refresh token expires (None if never logged in)."""
    try:
        tok = json.loads(TOKEN_FILE.read_text())
    except (OSError, ValueError):
        return None
    return (tok["refresh_obtained"] + REFRESH_LIFE - time.time()) / 86400


def access_token():
    """A valid access token, refreshed when older than 25 minutes (file-locked)."""
    with open(LOCK, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            tok = json.loads(TOKEN_FILE.read_text())
        except (OSError, ValueError):
            raise SchwabError(401, "not logged in; run: coach login") from None
        if time.time() - tok["access_obtained"] > 25 * 60:
            new = _token_call({"grant_type": "refresh_token", "refresh_token": tok["refresh_token"]})
            new.setdefault("refresh_token", tok["refresh_token"])
            _save(new, tok["refresh_obtained"])
            tok = new
        return tok["access_token"]


def call(method, path, body=None, params=None):
    """Makes an authorized API call. Returns (json_or_None, headers)."""
    url = f"{API}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Authorization": f"Bearer {access_token()}", "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return (json.loads(raw) if raw.strip() else None), dict(r.headers)
    except urllib.error.HTTPError as e:
        raise SchwabError(e.code, _error_text(e)) from None
    except OSError as e:
        raise SchwabError(0, str(e)) from None


# ---- market data -------------------------------------------------------------

def quotes(symbols):
    """Latest quotes: {symbol: {"last", "bid", "ask"}}."""
    data, _ = call("GET", "/marketdata/v1/quotes", params={"symbols": ",".join(symbols), "fields": "quote"})
    out = {}
    for sym, q in (data or {}).items():
        qq = q.get("quote", {})
        out[sym] = {"last": qq.get("lastPrice"), "bid": qq.get("bidPrice"), "ask": qq.get("askPrice")}
    return out


def candles_5min(symbol, start_ms=None):
    """Regular-hours 5-minute candles (oldest first): dicts with open/high/low/close/volume/datetime(ms).

    Always sends an explicit endDate of now. Without one, Schwab seems to stop at the previous day's close: the
    live scan got no bars for today on 12-08, with no errors. Default: 15 days back.
    """
    now = time.time()
    params = {"symbol": symbol, "periodType": "day", "frequencyType": "minute", "frequency": 5,
              "needExtendedHoursData": "false", "startDate": int(start_ms or (now - 15 * 86400) * 1000),
              "endDate": int(now * 1000)}
    data, _ = call("GET", "/marketdata/v1/pricehistory", params=params)
    return (data or {}).get("candles", [])


def market_hours(day):
    """Regular session for a YYYY-MM-DD date: (start_iso, end_iso) or None if closed."""
    data, _ = call("GET", "/marketdata/v1/markets", params={"markets": "equity", "date": day})
    eq = (data or {}).get("equity", {})
    info = eq.get("EQ") or eq.get("equity") or next(iter(eq.values()), {})
    if not info.get("isOpen"):
        return None
    reg = (info.get("sessionHours") or {}).get("regularMarket") or []
    return (reg[0]["start"], reg[0]["end"]) if reg else None


# ---- account and orders ------------------------------------------------------

def account_numbers():
    """[{accountNumber, hashValue}] for every linked account."""
    data, _ = call("GET", "/trader/v1/accounts/accountNumbers")
    return data or []


def account(hash_value):
    """Account details with positions."""
    data, _ = call("GET", f"/trader/v1/accounts/{hash_value}", params={"fields": "positions"})
    return (data or {}).get("securitiesAccount", {})


def spendable_cash(acct):
    """Settled cash Coach may use, never borrowed money. Conservative on purpose."""
    bal = acct.get("currentBalances", {})
    if acct.get("type") == "CASH":
        cash = bal.get("cashAvailableForTrading", 0.0) - max(0.0, bal.get("unsettledCash", 0.0))
    else:
        cash = min(bal.get("cashBalance", 0.0), bal.get("availableFunds", bal.get("cashBalance", 0.0)))
    return max(0.0, round(cash, 2))


def preview(hash_value, order):
    """Asks Schwab to check an order without placing it. Returns a list of reject messages."""
    data, _ = call("POST", f"/trader/v1/accounts/{hash_value}/previewOrder", body=order)
    rejects = ((data or {}).get("orderValidationResult") or {}).get("rejects") or []
    return [r.get("message") or r.get("activityMessage") or str(r) for r in rejects]


def place(hash_value, order):
    """Places an order. Returns the new order id."""
    _, headers = call("POST", f"/trader/v1/accounts/{hash_value}/orders", body=order)
    loc = headers.get("Location") or headers.get("location") or ""
    return loc.rstrip("/").rsplit("/", 1)[-1]


def get_order(hash_value, order_id):
    """Order details, including child orders."""
    data, _ = call("GET", f"/trader/v1/accounts/{hash_value}/orders/{order_id}")
    return data or {}


def cancel(hash_value, order_id):
    """Cancels a working order (ignores 'already done')."""
    try:
        call("DELETE", f"/trader/v1/accounts/{hash_value}/orders/{order_id}")
    except SchwabError as e:
        if e.status not in (400, 404):
            raise


def fill_price(order):
    """Average fill price of an order from its execution legs (None if not filled)."""
    total = qty = 0.0
    for act in order.get("orderActivityCollection") or []:
        for leg in act.get("executionLegs") or []:
            total += leg.get("price", 0) * leg.get("quantity", 0)
            qty += leg.get("quantity", 0)
    return round(total / qty, 4) if qty else None


def bracket_order(symbol, shares, limit, stop, target):
    """Buy with a limit; once filled, an OCO sells at the target or the stop (all DAY orders)."""
    leg = lambda instr: [{"instruction": instr, "quantity": shares,
                          "instrument": {"symbol": symbol, "assetType": "EQUITY"}}]
    return {
        "orderType": "LIMIT", "session": "NORMAL", "duration": "DAY", "price": f"{limit:.2f}",
        "orderStrategyType": "TRIGGER", "orderLegCollection": leg("BUY"),
        "childOrderStrategies": [{
            "orderStrategyType": "OCO",
            "childOrderStrategies": [
                {"orderType": "LIMIT", "session": "NORMAL", "duration": "DAY", "price": f"{target:.2f}",
                 "orderStrategyType": "SINGLE", "orderLegCollection": leg("SELL")},
                {"orderType": "STOP", "session": "NORMAL", "duration": "DAY", "stopPrice": f"{stop:.2f}",
                 "orderStrategyType": "SINGLE", "orderLegCollection": leg("SELL")},
            ]}],
    }


def market_sell(symbol, shares):
    """A plain market sell (used for the end-of-day exit)."""
    return {"orderType": "MARKET", "session": "NORMAL", "duration": "DAY", "orderStrategyType": "SINGLE",
            "orderLegCollection": [{"instruction": "SELL", "quantity": shares,
                                    "instrument": {"symbol": symbol, "assetType": "EQUITY"}}]}
