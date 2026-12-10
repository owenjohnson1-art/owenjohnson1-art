# Trading coach bot

**Status:** running in the homelab since 2026-12-01. I planned it and made every decision; an AI coding assistant wrote most of the code under my review.

Source: [code/trading-coach](../code/trading-coach/)

## What it is

A market-scanning bot with a phone/desktop app, built to teach me day-trading patterns before I risk real money.

- **Teaching lane:** scans large, liquid stocks for a 15-minute opening-range breakout confirmed by volume and VWAP. Every setup comes with a plain-English explanation, an entry, stop and target, and a position size for a practice (paper) account, where I place it myself.
- **Small real-money test:** the same rules on a separate low-priced watchlist with a fixed small budget. The bot proposes; **no order is placed until I approve it** in the app. It then rechecks the price, has the broker preview the order, and places a buy with an attached stop and target. It exits by end of day.
- **Scorecard and lessons:** after the close it scores every setup (target, stop or end-of-day exit, in R multiples) and writes a short lesson.
- **Replay:** the same strategy code replays recent weeks, so the rules are judged on data, not on how they feel. The first replay showed the strategy losing on large caps, which is now the next thing to study.

## How it's built

- Python standard library only (no third-party packages), SQLite in WAL mode, systemd services, in its own container.
- Broker REST API with OAuth (7-day refresh, file-locked token refresh, reminder before expiry).
- Installable web app (PWA) with a cartoon avatar whose mood follows the P&L.

## Security decisions

- **Least privilege by process:** the order-placing service and the web app run as different users. The web app can't read the broker tokens; it can only record approvals in the database.
- **Not on the internet:** the app listens on localhost and is reachable only through a private mesh VPN with HTTPS. The host firewall drops everything else, SSH is key-only, and unused services are removed.
- **App auth:** one-time pairing links create device cookies (HttpOnly, Secure, SameSite=Strict, stored only as hashes), tied to my VPN identity. Actions need a custom header and a same-origin check (CSRF). Strict Content Security Policy, a static-file whitelist and request size limits.
- **Order safety:** per-trade human approval, a spending ledger, settled-cash and day-trade rule checks, broker-side order preview, and no blind retry if an order call errors (it alerts me to check instead).
- **Verified:** unpaired requests are refused, forged origins and missing headers are rejected, path traversal fails, the app port is closed on the LAN, and the web user can't read secrets.

## Bug found in the first live days (2026-12-03)

The live bot reported "no setups" two days in a row, while the replay of those same days found four setups a day. Comparing live against replay pointed at the scanner's timing: it checked each 5-minute bar once, 20 seconds after it closed, and only accepted a breakout on that exact bar. I simulated the scan against the real day's data with the feed arriving 0 to 120 seconds late: with even 30 seconds of delay the old logic caught nothing, and a version that rescans every minute and accepts a breakout up to 15 minutes old caught all of them. Deployed the fix with the old version kept for rollback, plus a per-scan record of feed delay so the next live session can confirm it.

## The real cause (2026-12-10)

That fix was not enough: the bot still proposed nothing for three more market days. The per-scan record it added gave the answer. Every stock was answering without an error, but none had a price bar for the current day. The live request asked for "the last 10 days" with no end date, which appears to stop at the previous close, while the replay sent explicit dates and so always worked.

I ran the real bot loop over six past market days against a stubbed broker that refuses orders. The old request found nothing on any day; the corrected one found setups on all six. The same test covers a dead price feed and an expired login. The bot now warns me when it can't see current prices, and its daily scorecard no longer calls a blind day a quiet one. Confirmation against the live broker is still to come.

Lesson: my first simulation proved that late data *could* cause the symptom, not that it *did*. A bot that finds nothing must also report whether it could see anything.

*Skills: Python, REST/OAuth, SQLite, systemd hardening, firewalling, web security (CSRF, CSP, session design), PWA, trading-system risk controls*
