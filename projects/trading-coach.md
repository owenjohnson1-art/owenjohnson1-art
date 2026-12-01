# Trading coach bot

**Status:** running in the homelab since 2026-12-01. I planned it and made every decision; an AI coding assistant wrote most of the code under my review.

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

*Skills: Python, REST/OAuth, SQLite, systemd hardening, firewalling, web security (CSRF, CSP, session design), PWA, trading-system risk controls*
