"""Which emails are worth a phone push. Plain rules, no AI. Edit the lists below to tune it.

classify(m) -> (verdict, reason), where verdict is:
  "push"    send to the phone right away (watch) and list under "Needs you" in the morning brief
  "digest"  only counted in the morning brief (application receipts, Canvas grades)
  "drop"    ignored (job boards, ads, newsletters)
m is a message from lib_free.gmail_search: sender, addr, subject, bulk (True if it has a
List-Unsubscribe / bulk header, which newsletters and ads have and real people's emails don't).
Rules are checked top to bottom; the first match wins.
"""

import re

# Always worth knowing about, even from bulk senders.
PUSH_SUBJECT = [
    ("security", r"security alert|password (change|reset|was changed)|new (sign-?in|login|device)|trusted device"
                 r"|verification code|verify your (email|identity|account)|suspicious|unusual (sign|activity|login)"
                 r"|2-step|two-step|account (locked|access|compromised)|third-party access|link to an external account"),
    ("money", r"balance alert|low balance|overdraft|insufficient funds|payment (failed|declined|due|past due)"
              r"|card (declined|was used)|fraud|deposit (received|available|posted)|transfer (completed|failed|received)"
              r"|order (filled|executed)|trade confirmation|direct deposit"),
    ("job", r"\binterview|next steps?\b|job offer|offer letter|phone screen|schedule (a|your) (call|time|interview)"
            r"|background check|onboarding|we('d| would) like to (meet|speak|talk|move)|moving forward with you"),
    ("shared", r"shared with you|invited you to|has invited you"),
]

# Application receipts and school notifications: one line in the morning brief instead.
DIGEST = [
    ("applied", r"thank you for (applying|your application|your interest)|application (received|submitted|confirmation)"
                r"|we (have )?received your application|thanks for applying"),
]
DIGEST_SENDERS = [("canvas", "instructure.com")]

# Never pushed: job boards, social, marketing. Matched against the sender address.
DROP_SENDERS = [
    "indeed.com", "glassdoor.com", "ziprecruiter.com", "joinhandshake.com", "handshake", "clearancejobs.com",
    "linkedin.com", "jobcase.com", "monster.com", "dice.com", "jobs2careers", "talent.com",
    "reddit", "facebookmail.com", "instagram.com", "tiktok", "x.com", "twitter.com",
    "location-sharing", "drawnames",
]
DROP_SUBJECT = r"terms of (use|service)|privacy (policy|notice)|course evaluation|webcast|newsletter|% off|free \w+|deal"

# Words in a reply that mean a real conversation.
REPLY = r"^(re|fw|fwd)\s*:"

# Company robots: no-reply style mailboxes or marketing subdomains. Not a person, even without a bulk header.
AUTOMATED_LOCAL = r"no-?reply|do-?not-?reply|notification|alert|info|news|marketing|mailer|updates?|hello|service|support|account"
AUTOMATED_DOMAIN = r"^(e|em|email|mail|mailer|news|notification|notifications|info|mkt|marketing|comms|reply|updates?)\d*\."


def classify(m):
    subj, addr = m.get("subject", ""), m.get("addr", "")
    for name, pat in PUSH_SUBJECT:
        if re.search(pat, subj, re.I):
            return "push", name
    for name, pat in DIGEST:
        if re.search(pat, subj, re.I):
            return "digest", name
    for name, dom in DIGEST_SENDERS:
        if dom in addr:
            return "digest", name
    if any(d in addr for d in DROP_SENDERS):
        return "drop", "job board / social"
    if re.search(DROP_SUBJECT, subj, re.I):
        return "drop", "marketing"
    if re.search(REPLY, subj, re.I):
        return "push", "reply"
    if m.get("bulk"):
        return "drop", "bulk mail"
    local, _, domain = addr.partition("@")
    if re.search(AUTOMATED_LOCAL, local, re.I) or re.search(AUTOMATED_DOMAIN, domain, re.I):
        return "drop", "automated"
    return "push", "person"   # no unsubscribe header and nothing above: probably a real person
