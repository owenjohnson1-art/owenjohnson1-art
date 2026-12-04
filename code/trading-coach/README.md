# Trading coach bot (snapshot)

Python standard library only. Project write-up: [trading-coach.md](../../projects/trading-coach.md).

| File | Role |
|---|---|
| `strategy.py` | The rules: 15-minute opening-range breakout confirmed by volume and VWAP, the outcome scorer, position sizing. Pure functions, no I/O, so live trading, replay and the scorecard all share one implementation. |
| `replay.py` | Replays the strategy over recent market days to judge it on data. |
| `bot.py` | The service loop: scans every minute, sends explained setups, places a real order only after a human approves it, manages the bracket, exits before the close, scores the day. |
| `schwab.py` | Broker REST client: OAuth with a file-locked token refresh, market data, account, order preview and placement. Keys and tokens are read from an owner-only directory and never printed. |
| `common.py` | Shared config, SQLite schema (WAL) and notifications. |

Not published: the web app and CLI (they carry the app's authentication details) and deployment files.
