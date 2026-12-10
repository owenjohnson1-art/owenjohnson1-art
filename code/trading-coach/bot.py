"""Coach's main loop (systemd service coach-bot, runs as user coach).

Scans after every 5-minute bar, sends paper setups and real proposals, places a real order only
after the user approves it in the app, manages the open trade, exits at 15:50 and scores the day.
The web app never talks to Schwab: it only writes approvals/budget changes into the database.
"""
import json
import time
import traceback
from datetime import datetime, timedelta

import lesson
import schwab
import strategy
from common import (MAX_REAL_PRICE, PAPER_WATCHLIST, REAL_WATCHLIST, connect, kv_get, kv_set, log_event,
                    money, now_et, push, today_et, ET)

ACTIVE = ("approved", "placing", "working", "open", "exiting", "check")
WORKING_TIMEOUT = 10 * 60   # an unfilled entry is cancelled after 10 minutes
SCAN_EVERY = 60             # scan once a minute: Schwab's newest bar can arrive a minute or two late
STALE_LIMIT = 15 * 60       # a breakout older than this is too late to act on
BLIND_AFTER = 20            # this many scans in a row without current prices: tell the user
REMIND_HOUR = 8             # login reminders wait until 8:00 New York time (6:00 Mountain), not midnight


class Bot:
    """Holds state between ticks."""

    def __init__(self):
        self.db = connect()
        self.hours = {}            # day -> (open_dt, close_dt) or None
        self.done = {}             # "task:key" -> True, so each timed task runs once
        self.next = {}             # task -> earliest time it may run again
        self.last_error_push = 0

    # ---- helpers -------------------------------------------------------------

    def every(self, task, seconds):
        """True at most once per `seconds` for a task."""
        now = time.time()
        if now >= self.next.get(task, 0):
            self.next[task] = now + seconds
            return True
        return False

    def once(self, key):
        """True the first time a key is seen (per process; the database guards the rest)."""
        if key in self.done:
            return False
        self.done[key] = True
        return True

    def session(self, day):
        """Today's regular session as (open, close) New York datetimes, or None if closed."""
        if day not in self.hours:
            h = schwab.market_hours(day)
            self.hours[day] = None if h is None else tuple(
                datetime.fromisoformat(x).astimezone(ET) for x in h)
        return self.hours[day]

    def app_link(self, pid=None):
        """Link into the app (opens the proposal when given)."""
        base = kv_get(self.db, "app_url") or ""
        return (f"{base}/#p{pid}" if pid else base) or None

    def coach_money(self):
        """(equity, realized P&L): the budget plus everything Coach has made or lost."""
        realized = self.db.execute(
            "SELECT COALESCE(SUM(pnl), 0) FROM proposals WHERE lane='real' AND status='closed'").fetchone()[0]
        return kv_get(self.db, "budget") + realized, realized

    def set_status(self, state, note=""):
        """What the app's status line shows."""
        kv_set(self.db, "status", {"state": state, "note": note, "ts": time.time(),
                                   "login_days": schwab.login_days_left()})

    # ---- main tick -----------------------------------------------------------

    def tick(self):
        """One pass of the loop (every few seconds)."""
        kv_set(self.db, "heartbeat", time.time())
        left = schwab.login_days_left()
        awake = now_et().hour >= REMIND_HOUR
        if left is None or left <= 0:
            self.set_status("login", "Schwab login needed: run `coach login`.")
            if left is not None and awake and self.once(f"loginpush:{today_et()}"):
                push("Coach needs a Schwab login", "His 7-day login ran out. Run: coach login",
                     priority=4, tags=["warning"], click=self.app_link())
            return
        if left < 2 and awake and kv_get(self.db, "login_reminded") != today_et():
            push("Coach: Schwab login expires soon",
                 f"About {left * 24:.0f} hours left. Run `coach login` on the server.",
                 priority=4, tags=["key"], click=self.app_link())
            kv_set(self.db, "login_reminded", today_et())

        now = now_et()
        day = now.strftime("%Y-%m-%d")
        hours = self.session(day)
        if self.every("account", 120):
            self.snapshot_account()
        self.handle_approvals()
        if hours is None:
            self.set_status("closed", "Market closed today.")
            return
        open_dt, close_dt = hours
        if now < open_dt:
            self.set_status("waiting", f"Market opens at {open_dt.astimezone().strftime('%H:%M')}.")
            return
        if now < close_dt:
            self.set_status("paused" if kv_get(self.db, "paused") else "watching",
                            "Paused: no new real trades." if kv_get(self.db, "paused") else "Watching the market.")
            last_signal = min(datetime.combine(now.date(), strategy.LAST_SIGNAL, ET), close_dt - timedelta(minutes=30))
            bar_start = now.replace(second=0, microsecond=0, minute=now.minute - now.minute % 5)
            if now <= last_signal + timedelta(minutes=1) and self.every("scan", SCAN_EVERY):
                self.scan(day, bar_start)
            if self.every("expire", 30):
                self.expire_proposals(day, now >= last_signal)
            if self.every("manage", 20):
                self.manage_trades()
            if now >= close_dt - timedelta(minutes=10) and self.every("eod", 60):
                self.end_of_day_exit(day)
            return
        self.set_status("closed", "Market closed for the day.")
        if self.every("manage", 60):
            self.manage_trades()
        if now >= close_dt + timedelta(minutes=15) and not self.db.execute(
                "SELECT 1 FROM days WHERE day=?", (day,)).fetchone() and self.once(f"score:{day}"):
            self.scorecard(day)

    # ---- account -------------------------------------------------------------

    def snapshot_account(self):
        """Saves cash, account type and day-trade count for the app and the rules."""
        h = kv_get(self.db, "account_hash")
        if not h:
            return
        acct = schwab.account(h)
        positions = {p["instrument"]["symbol"]: p.get("longQuantity", 0) for p in acct.get("positions", [])
                     if p.get("instrument", {}).get("assetType") == "EQUITY"}
        bal = acct.get("currentBalances", {})
        mark = {}
        for p in self.db.execute("SELECT id, symbol, fill_price, shares FROM proposals WHERE lane='real' "
                                 "AND status IN ('open','exiting')"):
            q = schwab.quotes([p["symbol"]]).get(p["symbol"], {})
            if q.get("last"):
                mark[str(p["id"])] = {"last": q["last"], "pnl": round((q["last"] - p["fill_price"]) * p["shares"], 2)}
        kv_set(self.db, "account", {
            "type": acct.get("type"), "last4": kv_get(self.db, "account_last4"),
            "spendable": schwab.spendable_cash(acct), "round_trips": acct.get("roundTrips", 0),
            "equity": bal.get("liquidationValue") or bal.get("equity"), "positions": positions,
            "ts": time.time()})
        kv_set(self.db, "marks", mark)

    def pdt_blocked(self):
        """True when one more day trade would break the pattern-day-trader rule (margin under $25k)."""
        a = kv_get(self.db, "account") or {}
        return a.get("type") == "MARGIN" and (a.get("equity") or 0) < 25000 and (a.get("round_trips") or 0) >= 3

    def available(self):
        """Money Coach may put into a trade: his equity, capped by real settled cash."""
        equity, _ = self.coach_money()
        cash = (kv_get(self.db, "account") or {}).get("spendable", 0)
        return max(0.0, min(equity, cash))

    # ---- scanning ------------------------------------------------------------

    def scan(self, day, bar_start):
        """Checks every watchlist stock for today's breakout among the completed bars.

        Runs every minute, not once per bar: Schwab's newest bar often arrives late, and a scan that
        only accepted the bar that had just closed missed every setup. `exists` stops repeats, and a
        breakout older than STALE_LIMIT is ignored (too late to act on).
        """
        upto = int(bar_start.timestamp() * 1000)
        fresh_from = upto - STALE_LIMIT * 1000
        checked = signals = errors = 0
        newest = 0
        for sym in sorted(set(PAPER_WATCHLIST + REAL_WATCHLIST)):
            lanes = [lane for lane, lst in (("paper", PAPER_WATCHLIST), ("real", REAL_WATCHLIST)) if sym in lst]
            if all(self.exists(day, sym, lane) for lane in lanes):
                continue
            try:
                days = strategy.by_day(schwab.candles_5min(sym))
            except schwab.SchwabError as e:
                errors += 1
                log_event(self.db, "error", f"Price data for {sym} failed: {e}")
                continue
            checked += 1
            time.sleep(0.2)
            if day not in days:
                continue
            newest = max(newest, days[day][-1]["datetime"])
            s = strategy.find_signal(days[day], strategy.avg_bar_volume(days, day), upto=upto)
            if not s or s["bar_ts"] < fresh_from:
                continue
            signals += 1
            if sym in PAPER_WATCHLIST:
                self.new_paper(day, sym, s)
            if sym in REAL_WATCHLIST:
                self.new_real(day, sym, s)
        kv_set(self.db, "last_scan", {"ts": time.time(), "checked": checked, "signals": signals,
                                      "errors": errors, "newest_bar": newest / 1000 if newest else None})
        if checked or errors:
            self.watch_sight(day, newest >= fresh_from)

    def watch_sight(self, day, sees):
        """Counts scans with and without current prices, and warns once a day when Coach is blind."""
        s = kv_get(self.db, "sight") or {}
        if s.get("day") != day:
            s = {"day": day, "good": 0, "bad": 0, "bad_run": 0, "warned": False}
        s["good" if sees else "bad"] += 1
        s["bad_run"] = 0 if sees else s["bad_run"] + 1
        if s["bad_run"] >= BLIND_AFTER and not s["warned"]:
            log_event(self.db, "error", "No current prices from Schwab, so no setups can be found.")
            s["warned"] = True  # set first: a failed push must not repeat every minute
            push("Coach can't see today's prices",
                 f"Schwab hasn't sent current prices for {s['bad_run']} scans in a row, so he can't "
                 "find setups. This is a fault, not a quiet day.",
                 priority=4, tags=["warning"], click=self.app_link())
        kv_set(self.db, "sight", s)

    def exists(self, day, sym, lane):
        """True if this stock already had a setup today in this lane."""
        return self.db.execute("SELECT 1 FROM proposals WHERE day=? AND symbol=? AND lane=?",
                               (day, sym, lane)).fetchone() is not None

    def insert(self, day, sym, lane, s, shares, why, status):
        """Saves a setup and returns its id."""
        cur = self.db.execute(
            "INSERT INTO proposals(lane, day, symbol, created, bar_ts, entry, stop, target, range_hi, range_lo,"
            " vwap, vol_ratio, shares, why, status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (lane, day, sym, time.time(), s["bar_ts"], s["entry"], s["stop"], s["target"], s["range_hi"],
             s["range_lo"], s["vwap"], s["vol_ratio"], shares, why, status))
        return cur.lastrowid

    def new_paper(self, day, sym, s):
        """Records a paper setup and sends the teaching alert."""
        if self.exists(day, sym, "paper"):
            return
        bal = kv_get(self.db, "paper_balance")
        pct = kv_get(self.db, "paper_risk_pct")
        shares = strategy.paper_shares(s["entry"], s["stop"], bal, pct)
        risk = (s["entry"] - s["stop"]) * shares
        note = (f"Paper size: {shares} shares (about {money(shares * s['entry'])}), risking {money(risk)} "
                f"= {pct:g}% of your {money(bal)} paperMoney. In thinkorswim use a 1st-trigger OCO bracket.")
        pid = self.insert(day, sym, "paper", s, shares, strategy.explain(sym, s, note), "alert")
        push(f"📘 Paper setup: {sym} above {s['range_hi']:.2f}",
             strategy.explain(sym, s, note), priority=3, tags=["books"], click=self.app_link(pid))

    def new_real(self, day, sym, s):
        """Proposes a real trade if every rule allows it."""
        if self.exists(day, sym, "real") or kv_get(self.db, "paused") or not kv_get(self.db, "account_hash"):
            return
        if s["entry"] > MAX_REAL_PRICE or self.pdt_blocked():
            return
        busy = self.db.execute("SELECT 1 FROM proposals WHERE lane='real' AND day=? AND status IN "
                               "('proposed','approved','placing','working','open','exiting','closed','check')",
                               (day,)).fetchone()
        if busy:
            return
        shares = strategy.real_shares(s["entry"], self.available())
        if shares < 1:
            return
        cost = shares * s["entry"]
        risk = (s["entry"] - s["stop"]) * shares
        note = (f"Coach's size: {shares} shares, about {money(cost)} of his {money(self.coach_money()[0])}. "
                f"Worst case if the stop fills: about -{money(risk)}. Best case at target: +{money(risk * 2)}.")
        why = strategy.explain(sym, s, note)
        pid = self.insert(day, sym, "real", s, shares, why, "proposed")
        log_event(self.db, "proposal", f"Proposed buying {shares} {sym} near {s['entry']:.2f}.")
        push(f"💵 Coach wants to buy {shares} {sym}", why + "\n\nTap to approve or skip.",
             priority=5, tags=["moneybag"], click=self.app_link(pid))

    def expire_proposals(self, day, past_last_signal):
        """Auto-skips proposals once price runs away, falls to the stop, or the day's window ends."""
        rows = self.db.execute("SELECT * FROM proposals WHERE lane='real' AND status='proposed'").fetchall()
        if not rows:
            return
        q = schwab.quotes([r["symbol"] for r in rows])
        for r in rows:
            last = (q.get(r["symbol"]) or {}).get("last")
            risk = r["entry"] - r["stop"]
            why = None
            if r["day"] != day or past_last_signal:
                why = "the trading window closed"
            elif last and last >= r["entry"] + strategy.RUNAWAY * risk:
                why = f"price ran to {last:.2f}, too far past the entry"
            elif last and last <= r["stop"]:
                why = f"price fell to {last:.2f}, back to the stop: the breakout failed"
            if why:
                self.db.execute("UPDATE proposals SET status='expired', decided=? WHERE id=? AND status='proposed'",
                                (time.time(), r["id"]))
                log_event(self.db, "expired", f"{r['symbol']} proposal expired: {why}.")
                push(f"Coach: {r['symbol']} proposal expired", f"Skipped automatically because {why}.",
                     priority=2, tags=["hourglass"], click=self.app_link(r["id"]))

    # ---- approvals and orders ------------------------------------------------

    def handle_approvals(self):
        """Places orders for proposals the user approved in the app."""
        for r in self.db.execute("SELECT * FROM proposals WHERE lane='real' AND status='approved'").fetchall():
            n = self.db.execute("UPDATE proposals SET status='placing' WHERE id=? AND status='approved'",
                                (r["id"],)).rowcount
            if n:
                self.place_approved(r)

    def fail(self, r, status, why):
        """Marks a proposal as not traded and tells the user why."""
        self.db.execute("UPDATE proposals SET status=?, exit_reason=? WHERE id=?", (status, why, r["id"]))
        log_event(self.db, status, f"{r['symbol']}: {why}")
        push(f"Coach didn't buy {r['symbol']}", why, priority=4, tags=["no_entry"], click=self.app_link(r["id"]))

    def place_approved(self, r):
        """Rechecks the setup, previews the bracket order with Schwab, then places it."""
        h = kv_get(self.db, "account_hash")
        if kv_get(self.db, "paused"):
            return self.fail(r, "expired", "Coach is paused.")
        q = schwab.quotes([r["symbol"]]).get(r["symbol"], {})
        ask, last = q.get("ask"), q.get("last")
        risk = r["entry"] - r["stop"]
        cap = round(r["entry"] + strategy.RUNAWAY * risk, 2)
        if not ask or not last or ask > cap or last <= r["stop"]:
            return self.fail(r, "expired", f"By the time of approval the price ({last}) was outside the plan "
                                           f"(entry up to {cap:.2f}, stop {r['stop']:.2f}). Nothing was bought.")
        limit = round(min(ask, cap), 2)
        self.snapshot_account()
        shares = strategy.real_shares(limit, self.available())
        if shares < 1:
            return self.fail(r, "expired", "Not enough of Coach's budget or settled cash left for one share.")
        order = schwab.bracket_order(r["symbol"], shares, limit, r["stop"], r["target"])
        try:
            rejects = schwab.preview(h, order)
        except schwab.SchwabError as e:
            return self.fail(r, "rejected", f"Schwab's order check failed ({e.status}). Nothing was bought.")
        if rejects:
            return self.fail(r, "rejected", "Schwab rejected the order: " + "; ".join(rejects)[:500])
        try:
            oid = schwab.place(h, order)
        except schwab.SchwabError as e:
            # The order may or may not exist: never retry blindly.
            self.db.execute("UPDATE proposals SET status='check', exit_reason=? WHERE id=?",
                            (f"place failed: {e.status}", r["id"]))
            log_event(self.db, "error", f"Placing {r['symbol']} returned an error ({e.status}); check thinkorswim.")
            push("Coach: check thinkorswim", f"Placing the {r['symbol']} order returned an error ({e.status}). "
                 "It may or may not have gone through. Look in thinkorswim before anything else.",
                 priority=5, tags=["warning"])
            return
        self.db.execute("UPDATE proposals SET status='working', order_id=?, shares=?, decided=? WHERE id=?",
                        (oid, shares, time.time(), r["id"]))
        log_event(self.db, "order", f"Order placed: buy {shares} {r['symbol']} limit {limit:.2f}, "
                                    f"stop {r['stop']:.2f}, target {r['target']:.2f}.")
        push(f"Coach placed: buy {shares} {r['symbol']} at up to {limit:.2f}",
             f"Stop {r['stop']:.2f} and target {r['target']:.2f} are attached and run on Schwab's side.",
             priority=3, tags=["white_check_mark"], click=self.app_link(r["id"]))

    def manage_trades(self):
        """Follows working and open trades until they close."""
        h = kv_get(self.db, "account_hash")
        for r in self.db.execute("SELECT * FROM proposals WHERE lane='real' AND status IN "
                                 "('working','open','exiting')").fetchall():
            o = schwab.get_order(h, r["order_id"])
            if r["status"] == "working":
                self.check_entry(h, r, o)
            elif r["status"] == "open":
                self.check_exit(r, o)
            else:
                self.check_eod_sale(h, r)

    def check_entry(self, h, r, o):
        """Entry order: filled -> open; dead or too slow -> missed."""
        st = o.get("status")
        if st == "FILLED":
            px = schwab.fill_price(o)
            qty = int(o.get("filledQuantity") or r["shares"])
            self.db.execute("UPDATE proposals SET status='open', fill_price=?, fill_ts=?, shares=? WHERE id=?",
                            (px, time.time(), qty, r["id"]))
            log_event(self.db, "fill", f"Bought {qty} {r['symbol']} at {px:.2f}.")
            push(f"Coach bought {qty} {r['symbol']} at {px:.2f}",
                 f"Stop {r['stop']:.2f}, target {r['target']:.2f}. He sells by 15:50 either way.",
                 priority=3, tags=["chart_with_upwards_trend"], click=self.app_link(r["id"]))
        elif st in ("CANCELED", "REJECTED", "EXPIRED"):
            self.db.execute("UPDATE proposals SET status='missed', exit_reason=? WHERE id=?", (st.lower(), r["id"]))
            log_event(self.db, "missed", f"{r['symbol']} entry was {st.lower()}; nothing bought.")
        elif time.time() - (r["decided"] or time.time()) > WORKING_TIMEOUT and not o.get("filledQuantity"):
            schwab.cancel(h, r["order_id"])
            self.db.execute("UPDATE proposals SET status='missed', exit_reason='not filled in 10 min' WHERE id=?",
                            (r["id"],))
            log_event(self.db, "missed", f"{r['symbol']} entry didn't fill in 10 minutes; cancelled.")
            push(f"Coach cancelled {r['symbol']}", "The buy didn't fill within 10 minutes, so he cancelled it.",
                 priority=2, tags=["hourglass"])

    def children(self, o):
        """The OCO's two sell orders (target limit and stop)."""
        kids = []
        for c in o.get("childOrderStrategies") or []:
            kids += c.get("childOrderStrategies") or [c]
        return kids

    def close_trade(self, r, px, reason):
        """Records a finished trade and tells the user how it went."""
        pnl = round((px - r["fill_price"]) * r["shares"], 2)
        rr = round((px - r["fill_price"]) / (r["entry"] - r["stop"]), 2)
        self.db.execute("UPDATE proposals SET status='closed', exit_price=?, exit_ts=?, exit_reason=?, pnl=?, "
                        "r_mult=?, outcome=? WHERE id=?", (px, time.time(), reason, pnl, rr, reason, r["id"]))
        equity, _ = self.coach_money()
        log_event(self.db, "closed", f"Sold {r['shares']} {r['symbol']} at {px:.2f} ({reason}): {money(pnl)}.")
        word = {"target": "hit the target 🎯", "stop": "hit the stop 🛑", "close": "sold at the 15:50 exit ⏰"}[reason]
        push(f"Coach {word}: {money(pnl)} on {r['symbol']}",
             f"Bought {r['fill_price']:.2f}, sold {px:.2f} ({rr:+.2f}R). Coach now has {money(equity)}.",
             priority=3, tags=["moneybag"], click=self.app_link(r["id"]))

    def check_exit(self, r, o):
        """Open trade: closes it when the target or the stop filled."""
        for c in self.children(o):
            if c.get("status") == "FILLED":
                px = schwab.fill_price(c) or (r["target"] if c.get("orderType") == "LIMIT" else r["stop"])
                return self.close_trade(r, px, "target" if c.get("orderType") == "LIMIT" else "stop")

    def end_of_day_exit(self, day):
        """At 15:50: cancels unfilled entries and sells any open position at market."""
        h = kv_get(self.db, "account_hash")
        for r in self.db.execute("SELECT * FROM proposals WHERE lane='real' AND status IN ('working','open')"
                                 ).fetchall():
            o = schwab.get_order(h, r["order_id"])
            if r["status"] == "working" and o.get("status") != "FILLED":
                schwab.cancel(h, r["order_id"])
                self.db.execute("UPDATE proposals SET status='missed', exit_reason='end of day' WHERE id=?", (r["id"],))
                continue
            if r["status"] == "working":
                self.check_entry(h, r, o)
                r = self.db.execute("SELECT * FROM proposals WHERE id=?", (r["id"],)).fetchone()
                o = schwab.get_order(h, r["order_id"])
            for c in self.children(o):
                if c.get("status") == "FILLED":
                    return self.check_exit(r, o)
            for c in self.children(o):
                if c.get("orderId") and c.get("status") not in ("FILLED", "CANCELED", "REJECTED", "EXPIRED"):
                    schwab.cancel(h, c["orderId"])
            time.sleep(2)
            o = schwab.get_order(h, r["order_id"])
            if any(c.get("status") == "FILLED" for c in self.children(o)):
                return self.check_exit(r, o)
            self.snapshot_account()
            held = (kv_get(self.db, "account") or {}).get("positions", {}).get(r["symbol"], 0)
            qty = int(min(held, r["shares"]))
            if qty < 1:
                self.db.execute("UPDATE proposals SET status='check', exit_reason='position not found at exit' "
                                "WHERE id=?", (r["id"],))
                push("Coach: check thinkorswim", f"At 15:50 he couldn't find his {r['symbol']} shares to sell.",
                     priority=5, tags=["warning"])
                continue
            oid = schwab.place(h, schwab.market_sell(r["symbol"], qty))
            kv_set(self.db, f"exit_order_{r['id']}", oid)
            self.db.execute("UPDATE proposals SET status='exiting' WHERE id=?", (r["id"],))
            log_event(self.db, "exit", f"15:50 exit: selling {qty} {r['symbol']} at market.")

    def check_eod_sale(self, h, r):
        """Exiting trade: records the market sell once it fills."""
        oid = kv_get(self.db, f"exit_order_{r['id']}")
        o = schwab.get_order(h, oid) if oid else {}
        if o.get("status") == "FILLED":
            self.close_trade(r, schwab.fill_price(o), "close")

    # ---- after the close -----------------------------------------------------

    def scorecard(self, day):
        """Scores today's paper setups, sums Coach's real trades, writes the lesson and pushes it."""
        self.expire_proposals(day, True)
        paper = []
        for r in self.db.execute("SELECT * FROM proposals WHERE lane='paper' AND day=?", (day,)).fetchall():
            days = strategy.by_day(schwab.candles_5min(r["symbol"]))
            res = strategy.outcome(days.get(day, []), dict(r))
            if res:
                how, px, rr = res
                self.db.execute("UPDATE proposals SET outcome=?, exit_price=?, r_mult=?, status='scored' WHERE id=?",
                                (how, px, rr, r["id"]))
                paper.append({"symbol": r["symbol"], "entry": r["entry"], "stop": r["stop"], "target": r["target"],
                              "outcome": how, "exit": px, "r": rr, "vol_ratio": r["vol_ratio"]})
        real = [dict(x) for x in self.db.execute(
            "SELECT symbol, status, shares, fill_price, exit_price, exit_reason, pnl, r_mult FROM proposals "
            "WHERE lane='real' AND day=?", (day,))]
        equity, realized = self.coach_money()
        summary = {"day": day, "paper": paper, "real": real, "equity": equity, "realized": realized,
                   "budget": kv_get(self.db, "budget")}
        sight = kv_get(self.db, "sight") or {}
        good = sight.get("good", 0) if sight.get("day") == day else 0
        bad = sight.get("bad", 0) if sight.get("day") == day else 0
        summary["blind"] = good <= bad
        text = lesson.BLIND if summary["blind"] and not paper and not real else lesson.write(summary)
        self.db.execute("INSERT OR REPLACE INTO days(day, summary, lesson) VALUES(?,?,?)",
                        (day, json.dumps(summary), text))
        wins = sum(1 for p in paper if p["r"] > 0)
        today_pnl = sum(x["pnl"] or 0 for x in real)
        head = (f"Paper: {len(paper)} setups, {wins} winners, {sum(p['r'] for p in paper):+.1f}R. "
                f"Coach today: {money(today_pnl)}, total {money(realized)}, has {money(equity)}.")
        push(f"Coach's day {day}", head + "\n\n" + text[:2500], priority=3, tags=["bar_chart"],
             click=self.app_link())


def main():
    """Runs the loop forever; errors are logged and pushed at most once an hour."""
    bot = Bot()
    log_event(bot.db, "start", "Coach started.")
    while True:
        try:
            bot.tick()
        except Exception as e:  # keep running; one bad call must not stop the bot
            msg = f"{type(e).__name__}: {e}"
            log_event(bot.db, "error", msg)
            print(traceback.format_exc(), flush=True)
            if time.time() - bot.last_error_push > 3600:
                bot.last_error_push = time.time()
                push("Coach hit an error", msg[:500], priority=3, tags=["warning"])
            bot.set_status("error", msg[:200])
        time.sleep(5)


if __name__ == "__main__":
    main()
