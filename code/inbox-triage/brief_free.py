"""Morning brief without Claude: calendar, bank alert emails, email that needs you, Drive shares.

Usage: brief_free.py [--dry-run]   (dry run prints instead of sending)
Saves briefs/<date>.md (kept 30 days) and sends it to the home ntfy topic.
"""

import os
import re
import sys
import time as _time
from datetime import datetime, timedelta
from pathlib import Path

import lib_free as L
import mail_rules

BANK = os.environ.get("BANK_ALERT_QUERY", "from:your-bank.example")


def agenda():
    if not L.calendar_ready():
        return ["not set up (add GCAL_ICS_URLS)"]
    d = L.today()
    evs = L.calendar_events(L.day_start(d), L.day_start(d + timedelta(days=1)) + timedelta(hours=10))
    tomorrow = L.day_start(d + timedelta(days=1))
    lines = [L.fmt_event(e) for e in evs if e["start"] < tomorrow]
    timed = [e for e in evs if e["start"] < tomorrow and not e["all_day"]]
    for a, b in zip(timed, timed[1:]):
        if b["start"] < a["end"]:
            lines.append(f"! overlap: {a['title']} / {b['title']}")
    early = [L.fmt_event(e) for e in evs if e["start"] >= tomorrow and not e["all_day"]]
    if early:
        lines.append("Early tomorrow: " + "; ".join(early))
    return lines or ["nothing today"]


def bank_line(msg):
    """(signed amount, one-line description) from a bank alert, or (None, subject)."""
    text = L.clean(msg.get("body", ""), 4000)
    m = re.search(r"(An? [^$]{0,60}\$[\d,]+\.\d\d.*?)(?= Visit Alerts|$)", text)
    sentence = L.clean(m.group(1) if m else text, 160)
    amt = re.search(r"\$([\d,]+\.\d\d)", sentence)
    if not amt:
        return None, msg["subject"]
    value = float(amt.group(1).replace(",", ""))
    incoming = re.search(r"deposit|credit|refund|transfer from", msg["subject"] + " " + sentence, re.I)
    return (value if incoming else -value), sentence


def money():
    base = Path(L.HOME, "state/finance-baseline.txt")
    text = base.read_text() if base.exists() else ""
    since = re.search(r"(\d{4}-\d{2}-\d{2})", text)
    chk = re.search(r"Checking[^:]*:.*?balance \$([\d,]+\.\d\d)", text)
    lines, warn = [], []
    alerts = L.gmail_search(f"{BANK} after:{since.group(1).replace('-', '/')}" if since else f"{BANK} newer_than:2d",
                            limit=200, body=True)
    cutoff = datetime.now(L.TZ) - timedelta(hours=24)
    total = 0.0
    for a in alerts:
        amount, line = bank_line(a)
        if amount is not None and "checking" in line.lower():
            total += amount
        if a["date"] >= cutoff:
            sign = "" if amount is None else ("+" if amount > 0 else "-")
            lines.append(f"{a['date']:%-m/%-d} {sign} {line}")
        if re.search(r"overdraft|insufficient|fee|low balance|declined", a["subject"] + line, re.I) and a["date"] >= cutoff:
            warn.append(f"! {a['subject']}")
    if chk:
        est = float(chk.group(1).replace(",", "")) + total
        lines.append(f"Checking estimate: ${est:,.2f} (baseline {since.group(1) if since else '?'} + alerts; check the app)")
        if est < 50:
            warn.append("! Checking may be under $50")
    return warn + (lines or ["no bank alerts in the last 24 h"])


def emails():
    """Email worth your attention (mail_rules.py), plus one-line counts for receipts and Canvas."""
    keep, applied, canvas, skipped = [], [], set(), 0
    for m in L.gmail_search("in:inbox category:primary newer_than:1d", limit=80):
        verdict, why = mail_rules.classify(m)
        if verdict == "push":
            keep.append(f"{m['sender']}: {m['subject']}")
        elif why == "applied":
            applied.append(m["sender"])
        elif why == "canvas":
            canvas.add(m["subject"])          # Canvas sends many notices twice: count each once
        else:
            skipped += 1
    lines = keep[:12] or ["nothing that needs you"]
    if applied:
        lines.append(f"Application receipts: {len(applied)} ({', '.join(sorted(set(applied))[:6])})")
    if canvas:
        lines.append(f"Canvas: {len(canvas)} grade/course updates")
    if skipped:
        lines.append(f"Skipped {skipped} job-board, ad and newsletter emails")
    return lines


def drive():
    q = "newer_than:1d from:(drive-shares-dm-noreply OR drive-shares-noreply OR comments-noreply)"
    return [f"{m['subject']}" for m in L.gmail_search(q, limit=10)] or ["none"]


def section(name, fn):
    try:
        return [name] + [f"- {l}" for l in fn()]
    except Exception as e:  # one broken source shouldn't sink the brief
        return [name, f"- error: {L.clean(type(e).__name__ + ' ' + str(e), 120)}"]


def main():
    out = []
    out += section("AGENDA", agenda)
    if L.gmail_ready():
        out += [""] + section("MONEY", money) + [""] + section("EMAIL", emails) + [""] + section("DRIVE", drive)
    else:
        out += ["", "MONEY / EMAIL / DRIVE", "- not set up (add GMAIL_USER and GMAIL_APP_PASSWORD)"]
    brief = "\n".join(out)[:3800]

    if "--dry-run" in sys.argv:
        print(brief)
        return
    d = Path(L.HOME, "briefs")
    d.mkdir(exist_ok=True)
    (d / f"{L.today()}.md").write_text(brief + "\n")
    for old in d.glob("*.md"):
        if old.stat().st_mtime < _time.time() - 30 * 86400:
            old.unlink()
    if not L.notify_private(f"Morning brief {datetime.now(L.TZ):%a %b %-d}", brief, "sunrise"):
        L.notify_public("Morning brief not delivered", "The home ntfy server didn't accept today's brief. It is saved on the server in briefs/.")


if __name__ == "__main__":
    main()
