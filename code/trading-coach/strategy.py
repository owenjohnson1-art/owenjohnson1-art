"""The trading rules: 15-minute opening range breakout, confirmed by volume and VWAP.

All prices come from regular-hours 5-minute candles. Nothing here talks to Schwab or the database,
so the same code runs live, in the replay and in the after-close scorecard.
"""
from datetime import datetime, time as dtime

from common import ET

OPEN = dtime(9, 30)
RANGE_END = dtime(9, 45)
LAST_SIGNAL = dtime(15, 30)
EXIT_TIME = dtime(15, 50)
VOLUME_MULT = 1.5       # breakout bar volume must be >= 1.5x a normal 5-minute bar
REWARD_RISK = 2.0       # target is 2x the risk
RUNAWAY = 0.5           # proposal expires once price is 0.5R above the entry
MIN_RISK_PCT = 0.15     # skip setups whose stop is too tight to survive normal wiggle
MAX_RISK_PCT = 4.0      # ...or so wide the trade is mostly risk


def bar_time(c):
    """A candle's start time in New York."""
    return datetime.fromtimestamp(c["datetime"] / 1000, ET)


def by_day(candles):
    """Groups regular-session candles by New York date: {YYYY-MM-DD: [candles]} (oldest first)."""
    days = {}
    for c in candles:
        t = bar_time(c)
        if OPEN <= t.time() < dtime(16, 0):
            days.setdefault(t.strftime("%Y-%m-%d"), []).append(c)
    return days


def avg_bar_volume(days, before_day, lookback=5):
    """Average 5-minute volume over the previous `lookback` sessions (None if no history)."""
    prev = sorted(d for d in days if d < before_day)[-lookback:]
    vols = [c["volume"] for d in prev for c in days[d]]
    return sum(vols) / len(vols) if vols else None


def find_signal(day_bars, avg_vol, upto=None):
    """Looks for today's first valid breakout among completed bars (bars starting before `upto`).

    Returns a setup dict or None. A setup needs: the 9:30-9:45 range complete, a 5-minute close above
    the range high, that bar's volume >= VOLUME_MULT x normal, and the close above VWAP.
    """
    if not avg_vol:
        return None
    rng = [c for c in day_bars if OPEN <= bar_time(c).time() < RANGE_END]
    if len(rng) < 3:
        return None
    hi = max(c["high"] for c in rng)
    lo = min(c["low"] for c in rng)
    pv = vol = 0.0
    for c in day_bars:
        t = bar_time(c)
        if upto is not None and c["datetime"] >= upto:
            break
        pv += (c["high"] + c["low"] + c["close"]) / 3 * c["volume"]
        vol += c["volume"]
        if t.time() < RANGE_END:
            continue
        if t.time() >= LAST_SIGNAL:
            return None
        vwap = pv / vol if vol else c["close"]
        if c["close"] <= hi:
            continue
        # First close above the range: it either qualifies now or the day's breakout is spent.
        ratio = c["volume"] / avg_vol
        entry = c["close"]
        stop = round((hi + lo) / 2, 2)
        risk = entry - stop
        if ratio < VOLUME_MULT or entry <= vwap or risk <= 0:
            return None
        risk_pct = risk / entry * 100
        if not MIN_RISK_PCT <= risk_pct <= MAX_RISK_PCT:
            return None
        return {"bar_ts": c["datetime"], "entry": round(entry, 2), "stop": stop,
                "target": round(entry + REWARD_RISK * risk, 2), "range_hi": hi, "range_lo": lo,
                "vwap": round(vwap, 2), "vol_ratio": round(ratio, 2), "bar_time": t.strftime("%H:%M")}
    return None


def explain(sym, s, shares_note):
    """Plain-English reason for a setup, for the phone alert and the app."""
    risk = s["entry"] - s["stop"]
    return (f"{sym} broke out of its opening range. From 9:30 to 9:45 it traded between "
            f"{s['range_lo']:.2f} and {s['range_hi']:.2f}. The 5-minute bar ending after {s['bar_time']} "
            f"closed at {s['entry']:.2f}, above that high, on {s['vol_ratio']:.1f}x normal volume "
            f"(real buying, not drift), and above VWAP {s['vwap']:.2f} (buyers have paid up all day).\n"
            f"Stop {s['stop']:.2f}: the middle of the range. If price falls back there, the breakout failed.\n"
            f"Target {s['target']:.2f}: twice the risk, so one win pays for two losses.\n"
            f"Risk {risk:.2f}/share, reward {s['target'] - s['entry']:.2f}/share. {shares_note}")


def outcome(day_bars, s):
    """What happened after the signal: ('target'|'stop'|'close', exit_price, R multiple).

    Walks the later bars. If one bar touched both the stop and the target, it counts as the stop
    (we can't know the order, so we assume the worse one). Unresolved trades exit at the 15:50 bar.
    """
    risk = s["entry"] - s["stop"]
    last = None
    for c in day_bars:
        if c["datetime"] <= s["bar_ts"]:
            continue
        last = c
        if c["low"] <= s["stop"]:
            return "stop", s["stop"], -1.0
        if c["high"] >= s["target"]:
            return "target", s["target"], REWARD_RISK
        if bar_time(c).time() >= EXIT_TIME:
            break
    if last is None:
        return None
    px = last["close"]
    return "close", px, round((px - s["entry"]) / risk, 2)


def paper_shares(entry, stop, balance, risk_pct):
    """Shares for the paper lane: risk risk_pct of the balance, at most 25% of it in one stock."""
    risk = entry - stop
    by_risk = int(balance * risk_pct / 100 // risk)
    by_cash = int(balance * 0.25 // entry)
    return max(0, min(by_risk, by_cash))


def real_shares(price, available):
    """Whole shares Coach can buy with `available`, keeping 2% spare for price movement."""
    return int(available * 0.98 // price) if price > 0 else 0
