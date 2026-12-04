"""Shared helpers for the token-free scripts (no Claude, no AI).

Settings come from the environment (run-free.sh loads an env file outside the repo):
  NTFY_SELF_URL, NTFY_BRIEF_TOPIC, NTFY_BRIEF_TOKEN   private home ntfy (brief topic)
  NTFY_URL, NTFY_TOPIC                                public ntfy.sh, content-free failure notices only
  GMAIL_USER, GMAIL_APP_PASSWORD                      Gmail over IMAP, read-only (app password)
  GCAL_ICS_URLS                                       space-separated secret iCal addresses of the calendars
"""

import email
import email.header
import email.utils
import html
import imaplib
import os
import re
import urllib.request
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo(os.environ.get("LOCAL_TZ", "UTC"))
HOME = os.path.expanduser("~/homelab")


def clean(text, limit=300):
    """One line of plain printable text."""
    text = re.sub(r"[\x00-\x1f\x7f​-‏﻿]", " ", str(text or ""))
    return " ".join(text.split())[:limit]


# ---------- ntfy ----------

def _post(url, body, title, tags, token=None, priority=None):
    req = urllib.request.Request(url, data=body.encode(), method="POST")
    req.add_header("Title", clean(title, 120).encode("ascii", "replace").decode())
    req.add_header("Tags", tags)
    if priority:
        req.add_header("Priority", priority)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=20) as r:
        return 200 <= r.status < 300


def notify_private(title, body, tags="bell"):
    """Home ntfy (keeps email/calendar text at home). Returns True if accepted."""
    url = f"{os.environ['NTFY_SELF_URL']}/{os.environ['NTFY_BRIEF_TOPIC']}"
    try:
        return _post(url, body, title, tags, os.environ.get("NTFY_BRIEF_TOKEN"))
    except Exception:
        return False


def notify_public(title, body, tags="warning", priority=None):
    """ntfy.sh. Only for homelab problems and content-free notices (works when the server is down)."""
    url = f"{os.environ['NTFY_URL']}/{os.environ['NTFY_TOPIC']}"
    try:
        return _post(url, body, title, tags, priority=priority)
    except Exception:
        return False


# ---------- Gmail (IMAP, read-only) ----------

def gmail_ready():
    return bool(os.environ.get("GMAIL_USER") and os.environ.get("GMAIL_APP_PASSWORD"))


def _dec(value):
    parts = email.header.decode_header(value or "")
    return "".join(p.decode(c or "utf-8", "replace") if isinstance(p, bytes) else p for p, c in parts)


def _body_text(msg):
    """Plain text of a message (HTML stripped if there is no text part)."""
    plain, htm = None, None
    for part in msg.walk():
        ctype = part.get_content_type()
        if part.get_content_maintype() == "multipart" or part.get_filename():
            continue
        payload = part.get_payload(decode=True) or b""
        text = payload.decode(part.get_content_charset() or "utf-8", "replace")
        if ctype == "text/plain" and plain is None:
            plain = text
        elif ctype == "text/html" and htm is None:
            htm = text
    if plain and "<div" not in plain:
        return plain
    text = htm or plain or ""
    text = re.sub(r"(?is)<(style|script|head)\b.*?</\1>", " ", text)
    text = re.sub(r"(?is)<!--.*?-->", " ", text)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", text)
    return html.unescape(re.sub(r"<[^>]+>", " ", text))


def gmail_search(query, limit=40, body=False):
    """Gmail search (same syntax as the search box). Read-only: the mailbox is opened with EXAMINE.

    Returns newest first: dicts with id, date (aware datetime), sender, subject, and body if asked.
    """
    imap = imaplib.IMAP4_SSL("imap.gmail.com", timeout=30)
    try:
        imap.login(os.environ["GMAIL_USER"], os.environ["GMAIL_APP_PASSWORD"])
        imap.select('"[Gmail]/All Mail"', readonly=True)
        typ, data = imap.uid("SEARCH", "X-GM-RAW", '"' + query.replace('"', '\\"') + '"')
        uids = (data[0] or b"").split()[-limit:]
        out = []
        for uid in reversed(uids):
            what = "(X-GM-MSGID BODY.PEEK[])" if body else \
                "(X-GM-MSGID BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE LIST-UNSUBSCRIBE LIST-ID PRECEDENCE)])"
            typ, parts = imap.uid("FETCH", uid, what)
            if typ != "OK" or not parts or not isinstance(parts[0], tuple):
                continue
            meta, raw = parts[0]
            gid = re.search(rb"X-GM-MSGID (\d+)", meta)
            msg = email.message_from_bytes(raw)
            name, addr = email.utils.parseaddr(_dec(msg.get("From")))
            try:
                when = email.utils.parsedate_to_datetime(msg.get("Date")).astimezone(TZ)
            except Exception:
                when = datetime.now(TZ)
            item = {"id": gid.group(1).decode() if gid else uid.decode(), "date": when,
                    "sender": clean(name or addr, 60), "addr": addr.lower(), "subject": clean(_dec(msg.get("Subject")), 150),
                    "bulk": bool(msg.get("List-Unsubscribe") or msg.get("List-Id")
                                 or (msg.get("Precedence") or "").lower() in ("bulk", "list", "junk"))}
            if body:
                item["body"] = _body_text(msg)
            out.append(item)
        return out
    finally:
        try:
            imap.logout()
        except Exception:
            pass


# ---------- Google Calendar (secret iCal addresses) ----------

def calendar_ready():
    return bool(os.environ.get("GCAL_ICS_URLS", "").split())


def calendar_events(start, end):
    """Events (recurring ones expanded) overlapping [start, end) across every calendar in GCAL_ICS_URLS."""
    import icalendar
    import recurring_ical_events

    events = []
    for url in os.environ.get("GCAL_ICS_URLS", "").split():
        with urllib.request.urlopen(url, timeout=30) as r:
            cal = icalendar.Calendar.from_ical(r.read())
        for ev in recurring_ical_events.of(cal).between(start, end):
            s, e = ev.decoded("DTSTART"), ev.decoded("DTEND") if ev.get("DTEND") else None
            all_day = not isinstance(s, datetime)
            if all_day:
                s = datetime.combine(s, time.min, TZ)
                e = datetime.combine(e, time.min, TZ) if e else s + timedelta(days=1)
            else:
                s = s.astimezone(TZ) if s.tzinfo else s.replace(tzinfo=TZ)
                e = (e.astimezone(TZ) if e.tzinfo else e.replace(tzinfo=TZ)) if e else s
            if str(ev.get("STATUS", "")).upper() == "CANCELLED":
                continue
            events.append({
                "uid": str(ev.get("UID", "")),
                "title": clean(ev.get("SUMMARY", "(no title)"), 100),
                "place": clean(ev.get("LOCATION", ""), 60),
                "start": s, "end": e, "all_day": all_day,
                "stamp": str(ev.get("LAST-MODIFIED", "")) + "|" + str(ev.get("SEQUENCE", "")),
            })
    # One key per event; each repeat of a recurring event gets its own key (UID@start).
    counts = {}
    for e in events:
        counts[e["uid"]] = counts.get(e["uid"], 0) + 1
    for e in events:
        if counts[e["uid"]] > 1:
            e["uid"] += f"@{e['start']:%Y%m%dT%H%M}"
    return sorted(events, key=lambda x: x["start"])


def fmt_event(ev, with_day=False):
    day = f"{ev['start']:%a %b %-d} " if with_day else ""
    when = "all day" if ev["all_day"] else f"{ev['start']:%-I:%M%p}".lower()
    place = f" @ {ev['place']}" if ev["place"] else ""
    return f"{day}{when} {ev['title']}{place}"


def today():
    return datetime.now(TZ).date()


def day_start(d: date):
    return datetime.combine(d, time.min, TZ)
