"""Inbox and calendar watch without Claude. Run every 15 minutes; silent when nothing is new.

New Primary-inbox email that mail_rules.py says is worth it, and new / changed / cancelled calendar events
(next 60 days) go to the home ntfy, once each. Everything else waits for the morning brief.
The first run only records what is there, so it doesn't flood the phone.
Usage: watch_free.py [--dry-run]
"""

import json
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import lib_free as L
import mail_rules

STATE = Path(L.HOME, "state")
SEEN = STATE / "watch-free-seen.txt"
CAL = STATE / "watch-free-calendar.json"
FAIL = STATE / "watch-free-failing-since"
DRY = "--dry-run" in sys.argv


def send(title, text, tags):
    if DRY:
        print(f"[{title}] {text}")
        return True
    return L.notify_private(title, text, tags)


def check_email():
    first = not SEEN.exists()
    seen = set(SEEN.read_text().split()) if not first else set()
    new = []
    for m in L.gmail_search("in:inbox category:primary newer_than:1d", limit=30):
        if m["id"] in seen:
            continue
        verdict, why = mail_rules.classify(m)
        if DRY:
            print(f"  {verdict:6} {why:18} {m['sender'][:28]}: {m['subject'][:70]}")
        if first or verdict != "push" or send("New email", f"{m['sender']}: {m['subject']}", "email"):
            seen.add(m["id"])
            new.append(m["id"])
    if not DRY:
        SEEN.write_text("\n".join(list(seen)[-3000:]) + "\n")


def check_calendar():
    now = datetime.now(L.TZ)
    evs = {e["uid"]: e for e in L.calendar_events(now - timedelta(days=1), now + timedelta(days=60))}
    first = not CAL.exists()
    old = json.loads(CAL.read_text()) if not first else {}
    keep = {}
    for uid, e in evs.items():
        text = L.fmt_event(e, with_day=True)
        keep[uid] = {"stamp": e["stamp"], "text": text, "start": e["start"].isoformat()}
        if first:
            continue
        if uid not in old:
            ok = send("Calendar: new", text, "calendar")
        elif old[uid]["stamp"] != e["stamp"] and old[uid]["text"] != text:
            ok = send("Calendar: changed", f"{text} (was: {old[uid]['text']})", "calendar")
        else:
            continue
        if not ok:
            keep[uid] = old.get(uid, {"stamp": "", "text": "", "start": e["start"].isoformat()})  # retry next run
    for uid, o in old.items():
        if uid not in evs and datetime.fromisoformat(o["start"]) > now:
            if not send("Calendar: cancelled", o["text"], "calendar"):
                keep[uid] = o
    if not DRY:
        CAL.write_text(json.dumps(keep))


def main():
    STATE.mkdir(exist_ok=True)
    errors = []
    for ready, fn in ((L.gmail_ready, check_email), (L.calendar_ready, check_calendar)):
        if ready():
            try:
                fn()
            except Exception as e:
                errors.append(f"{fn.__name__}: {type(e).__name__} {L.clean(str(e), 150)}")
    if errors:
        print("\n".join(errors), file=sys.stderr)
        if not FAIL.exists():
            FAIL.write_text(str(int(time.time())))
        elif time.time() - int(FAIL.read_text() or 0) > 7200 and not Path(str(FAIL) + ".warned").exists():
            L.notify_public("Inbox watch failing", "The email/calendar watch has failed for 2 hours. See watch-logs/ on the server.")
            Path(str(FAIL) + ".warned").touch()
        sys.exit(1)
    FAIL.unlink(missing_ok=True)
    Path(str(FAIL) + ".warned").unlink(missing_ok=True)


if __name__ == "__main__":
    main()
