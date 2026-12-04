"""Replays the strategy over recent market days, so the user sees what Coach would have done."""
import time

import schwab
import strategy
from common import (MAX_REAL_PRICE, PAPER_WATCHLIST, REAL_WATCHLIST, connect, kv_get, kv_set, money,
                    today_et, now_et)


def history(symbols, days):
    """5-minute candles for each symbol, grouped by day: {sym: {day: [candles]}}."""
    start = (time.time() - days * 1.45 * 86400) * 1000
    out = {}
    for sym in symbols:
        try:
            out[sym] = strategy.by_day(schwab.candles_5min(sym, start_ms=start))
        except schwab.SchwabError:
            out[sym] = strategy.by_day(schwab.candles_5min(sym))
        time.sleep(0.3)
    return out


def replay_lane(hist, symbols, real_budget=None):
    """All signals and outcomes. With real_budget: only one trade a day, only affordable stocks."""
    today = today_et()
    finished_today = now_et().hour >= 16
    trades = []
    all_days = sorted({d for s in symbols for d in hist.get(s, {})})
    for day in all_days:
        if day == today and not finished_today:
            continue
        found = []
        for sym in symbols:
            days = hist.get(sym, {})
            if day not in days:
                continue
            s = strategy.find_signal(days[day], strategy.avg_bar_volume(days, day))
            if not s:
                continue
            res = strategy.outcome(days[day], s)
            if not res:
                continue
            found.append((s["bar_ts"], sym, s, res))
        found.sort()
        if real_budget is not None:
            found = [f for f in found if f[2]["entry"] <= MAX_REAL_PRICE
                     and strategy.real_shares(f[2]["entry"], real_budget) >= 1][:1]
        for _, sym, s, (how, px, r) in found:
            shares = strategy.real_shares(s["entry"], real_budget) if real_budget else None
            trades.append({"day": day, "symbol": sym, "time": s["bar_time"], "entry": s["entry"],
                           "stop": s["stop"], "target": s["target"], "outcome": how, "exit": px, "r": r,
                           "shares": shares,
                           "pnl": round((px - s["entry"]) * shares, 2) if shares else None})
    return {"days": len([d for d in all_days if d != today or finished_today]), "trades": trades,
            "wins": sum(1 for t in trades if t["r"] > 0), "total_r": round(sum(t["r"] for t in trades), 2)}


def run(days=20):
    """Runs the replay for both lanes, saves it for the app and prints a summary."""
    db = connect()
    budget = kv_get(db, "budget")
    hist = history(sorted(set(PAPER_WATCHLIST + REAL_WATCHLIST)), days)
    result = {"made": time.time(), "paper": replay_lane(hist, PAPER_WATCHLIST),
              "real": replay_lane(hist, REAL_WATCHLIST, real_budget=budget), "budget": budget}
    kv_set(db, "replay", result)
    for lane in ("paper", "real"):
        r = result[lane]
        n = len(r["trades"])
        line = f"{lane}: {r['days']} days, {n} trades, {r['wins']} wins, total {r['total_r']:+}R"
        if lane == "real":
            line += f", P&L on {money(budget)}: {money(sum(t['pnl'] or 0 for t in r['trades']))}"
        print(line)
        for t in r["trades"]:
            print(f"  {t['day']} {t['time']} {t['symbol']:5} in {t['entry']:.2f} -> {t['outcome']:6} "
                  f"{t['exit']:.2f} ({t['r']:+.2f}R)")
    return result
