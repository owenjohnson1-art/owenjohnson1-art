# Inbox triage and morning brief (snapshot)

Replaced scheduled AI-agent jobs with plain Python so routine checks cost nothing and untrusted email never reaches a language model. Gmail is opened read-only over IMAP; the calendar comes from iCal feeds.

| File | Role |
|---|---|
| `mail_rules.py` | The triage rules: push (security, money, interview, replies, real people, shares), digest (application receipts, course notices), drop (job boards, ads, bulk mail detected from list headers and automated sender patterns). Tested on three days of real mail: 101 emails down to 12 pushes. |
| `watch_free.py` | Runs every 15 minutes; pushes only what the rules call important, once each. Also watches the calendar for new, changed and cancelled events. |
| `brief_free.py` | The 6 a.m. brief: agenda, bank alert summary, email that needs attention, shared files. |
| `lib_free.py` | Shared helpers: notifications, read-only IMAP search, iCal parsing. |

Settings and credentials come from environment variables loaded from a file outside the repo.
