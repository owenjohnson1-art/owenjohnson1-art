# Activity log

Newest first. Each entry: what I did, and the skills involved.

## 2026-12-12

- Built a [fast clip cutter](projects/video-pipeline.md#fast-clip-cutter-2026-12-12) that turns a long talking video into vertical, captioned clip drafts for human review: local speech-to-text with word timings, an LLM that proposes moments as JSON (optional; a hand-written list works too), pause removal, face-detection reframing to 9:16, and burned-in word captions through one FFmpeg filter graph per clip. On a 44-minute public-domain interview it produced 10 clips in about 2.5 minutes, against hours for the earlier render pipeline. The first test cut the speaker in half with a centre crop; added OpenCV face tracking and verified it on every clip. *Python, FFmpeg, speech-to-text, computer vision, LLM integration, performance*
- Linked two AI assistants through a [shared memory database](projects/ai-shared-memory.md), so planning done in one is visible to the other and paid tokens go to building: a SQLite table of decisions, tasks and ideas with a small Python CLI that both use, plus an input filter that refuses IP addresses, MAC addresses and key/password patterns before anything is stored. Gave the second assistant a written role and rules, and limited its trust to one folder kept out of cloud sync. Tested both directions: the filter blocked planted secrets, and the second assistant read the shared history and added an entry of its own. *Python, SQLite, data-loss prevention, least privilege, workflow design*
- Tuned a multi-monitor setup: read each display's EDID to find a projector's true native resolution (1080p behind its "4K" label), set full-range RGB output, and enabled GPU scheduling and windowed-game optimizations. *Windows administration, display/EDID troubleshooting*

## 2026-12-10

- Found the deeper reason the [trading coach bot](projects/trading-coach.md) never proposed a trade, after my 2026-12-03 fix turned out not to be enough. The scan telemetry added then showed all 18 stocks answering without errors but with no price bars for the current day: the live request left out an end date, while the replay sent one. Ran the real bot loop over six past market days with a stubbed broker that blocks orders: the old request found 0 setups, the corrected one found setups on all six days. Also made silent failure visible: a warning when current prices stop arriving, a scorecard that says "couldn't see" instead of "no setups", login reminders at a useful hour, and a content-free backup alert for when the phone is off the VPN. Deployed with a rollback copy; confirmation against the live broker is still to come. *Root-cause analysis, observability, simulation testing, Python, change control*

## 2026-12-03

- Published sanitized source for two projects under [code/](code/): the trading coach bot (strategy, replay, scanner/order loop, broker client) and the rule-based inbox triage. Reviewed every file for secrets and personal details first and left out the parts that describe the live app's authentication. *Python, secure publishing, code review*
- Found why the [trading coach bot](projects/trading-coach.md) sent no setups on its first live days: comparing live results with a replay of the same days, then simulating the scanner with a delayed price feed, showed that its once-per-bar check missed every breakout when data arrived even 30 seconds late. Fixed it to rescan every minute with a freshness window, proved the fix on the same simulation, deployed with a rollback copy, and added scan telemetry to confirm it live. *Debugging, simulation/testing, Python, change control*
- Replaced "forward every email" in my rule-based inbox watch with a triage rule set: security, money, interview and reply mail is pushed; job-board alerts, ads and bulk mail (detected from list headers and automated sender patterns) are dropped; application receipts and course notices become one line in the morning brief. Tested on three days of real mail before deploying: 101 emails down to 12 pushes, none of them noise. *Python, IMAP, rule design, testing on real data*
- Ran a read-only security review of an Android handheld over ADB (installed apps and their sources, accessibility and device-admin grants, special app access, proxy/VPN/DNS settings, patch level and verified-boot state), then tuned its emulator configs from backed-up copies. *Android security, ADB, configuration management*

## 2026-12-01

- Built a [trading coach bot](projects/trading-coach.md): a market scanner that teaches a breakout strategy with explained practice setups, plus a small real-money test where no order is placed without my approval in its app. Separated the order-placing service from the web app by user so the app can't read broker tokens, kept the app off the internet behind a mesh VPN with HTTPS, and added device pairing, CSRF and CSP protections. Probed each control after deploying. A replay of the last 21 market days showed the strategy losing on large caps, which is the next thing to study. *Python, OAuth/REST, SQLite, systemd hardening, web security, risk controls*
- Moved the morning briefing and inbox watch to read-only IMAP and calendar feeds with no AI in the loop, and fixed a config parsing bug that came from a password pasted with spaces. *Python, automation, troubleshooting*

## 2026-11-26

- Hosted an always-on game server for friends on other platforms: a new container running the official Linux dedicated server as an unprivileged user under a hardened systemd unit (read-only system, private tmp, no new privileges), a FIFO console so the world saves on every stop, scheduled saves, and inclusion in the nightly backups. Planned its exposure before opening anything: its own isolated VLAN, a single forwarded TCP port, a deny rule back to the home LAN, and logging on every policy. *Linux, systemd hardening, network segmentation, firewall/NAT design*
- Replaced four scheduled AI-agent jobs (twice-daily health check, morning briefing, 15-minute inbox/calendar watch, daily job search) with plain Python scripts, so routine checks cost nothing and the AI budget goes to building. The health check now applies fixed rules to the same read-only snapshot (pool, SMART, scrub age, storage, containers, backups, network devices, new clients) and only alerts when problems change. Email reading moved to read-only IMAP and the calendar to iCal feeds, with no language model in the loop, which also removes the prompt-injection risk from untrusted email. Kept the old jobs paused, not deleted, and dry-ran every replacement first. *Python, cost control, automation, rule-based monitoring, IMAP/iCal, change control*

## 2026-11-12

- Turned the unattended build loop into a two-agent team: a builder that does one task per run, and a reviewer on a stronger model that reads each commit with fresh eyes, has no edit tools, and sends real problems back (two rounds, then the findings are logged and the build moves on). Tested the pass path with real runs and the reject paths with a stub in place of the AI tool. *Multi-agent design, separation of duties, test doubles, Bash*
- Trimmed the server: shut down two containers I no longer use (one was an anonymity-network relay, so it also removes exposure) and archived a leftover app folder, keeping everything restorable. Updated the health check so the stopped containers aren't reported as faults. *Attack-surface reduction, housekeeping, change control*
- Specified [Book Watch](projects/book-watch.md), a market-data anomaly monitor: public exchange order-book feeds, 1-minute bars, robust baselines (median/MAD), six detectors, rate-limited phone alerts, and tracking of what the price did after each alert. Alerts only, no trading and no keys. Had a second AI model review the draft, adopted three of its points (book checksum resets, SQLite WAL and retention, event-time bars) and corrected others (per-connection pragmas, Decimal parsing so checksums work, capture off by default to protect disk). *System design, data pipelines, statistics, design review, untrusted-input handling*
- Made the unattended build loop survive subscription usage limits: it reads the reset time from the tool's message, sleeps until then and carries on, so a build can run for days. Added a working-hours window and a pause file, and tested the time parsing against several message formats. *Bash, automation, resilience, cost control*
- Split AI work between two agents: an interactive one for planning and review, and the always-on server agent for scheduled jobs. Moved a daily web-research job to the server; because web pages are untrusted input and that container holds read-only infrastructure keys, the run gets web tools only (no shell or file access) and a separate script validates its JSON output and writes the files. *Prompt-injection defence, least privilege, system design*

## 2026-11-08

- Self-hosted the notification server so the private briefing never leaves home: login required, deny-all default, separate read-only and post-only accounts, and access rules verified. Kept outage alerts on the public service so they still arrive if the server is down. *Privacy, self-hosting, Docker, access control, alert design*
- Added a scheduled 6am briefing (calendar, email, shared files) to the homelab's monitoring agent. Because email is attacker-controlled input, limited the run to read-only tools and blocked every send, delete, share and shell tool, so prompt injection has nothing to act with. *Prompt-injection defence, least privilege, automation*

## 2026-11-02

- Built the first shot of a GPU-rendered 3D shot library: a scripted Blender scene (volumetric atmosphere, layered clouds, camera move), reviewed through preview stills before a 97-minute full render, then encoded on the server for the video template. *Blender/Python, 3D lighting, render pipelines*
- Benchmarked 3D rendering for the video pipeline: one cinematic Blender frame took 59 s on the server's CPU against 9–14 s on a laptop RTX GPU. Found the GPU was shared with other running apps, and decided to render a reusable shot library on the GPU while the server keeps compositing. *Performance testing, capacity planning*
- Upgraded the video template with real-time 3D (lander and planet shots in three.js, CPU-rendered) and a public-domain footage pipeline (NASA image/video library and Goddard SVS, with automatic credits). Diagnosed an out-of-memory kill from host logs and resized the container. *3D graphics, shaders, media licensing, Linux troubleshooting*

## 2026-11-01

- Planned a science channel (format, schedule, visual style) and had the AI agent rebuild the video template around an animated, data-driven "descent" with a live altitude/temperature/pressure HUD, NASA imagery with automatic credits, face-cam cuts and a synthesised sound bed. Fact-checked the first script against sources and cut render file size 6×. *TypeScript/React, Python (NumPy/SciPy), data visualisation, research, performance tuning*
- Started a [self-hosted video pipeline](projects/video-pipeline.md): one voiceover becomes a captioned explainer video and vertical shorts. Built a new container with local speech-to-text, a React video template and a self-hosted scheduler; fixed a caption layout bug and made renders about 5× faster. *Linux, Docker, FFmpeg, Python, TypeScript/React, performance tuning*
- Wrapped up Exposure Check as a finished prototype: it proved the AI-assisted workflow (isolated build box, task loop, test/type/security gates), and I decided not to launch it. *Project scoping, prioritisation*
- Set up an engineering toolchain for AI-assisted development: static type checking (Pyright) and a 95% test-coverage floor as merge gates, language-server navigation and a code knowledge graph to cut token use, a security-warning plugin, and a cheaper model for routine tasks. *Developer tooling, quality engineering, cost control*
- Ran a full security review of Exposure Check. Four issues fixed, each with a regression test: unbounded memory use on large certificate-log replies, a slow-read connection that could pile up, an unbounded SPF redirect chain, and terminal escape injection in CLI output. *Application security, DoS hardening, secure code review*
- Decided to enforce an 8 KB request-size cap in the app as well as at the proxy (defence in depth); verified oversized and chunked uploads get HTTP 413 while normal reports still work. *Defence in depth, DoS hardening*
- Made Exposure Check deploy-ready behind a Caddy reverse proxy (Docker Compose, automatic HTTPS, the app not exposed directly). The app trusts forwarded client IPs only from the proxy's fixed address; verified through a live proxy that spoofed `X-Forwarded-For` headers are ignored and each visitor gets their own rate limit. *Reverse proxies, Docker, header spoofing, rate limiting*
- Reviewed the finished Exposure Check build: ran the test suite and linter, checked results against real domains, and audited the network code against the passive-only rule. *Code review, QA*
- Found a server-side request forgery (SSRF) gap: a domain pointing at a private address would make the server fetch internal hosts or cloud metadata. Specified the fix (allow only public addresses, connect to the checked IP to stop DNS rebinding) and verified it against loopback, private and link-local test domains. *Application security, SSRF, secure design*

## 2026-10-31

- Decided the scan scope for Exposure Check's HTTPS check: one plain HTTP request to test the redirect, and up to 3 same-site redirects so headers are judged on the real homepage. Kept the tool strictly passive. *Security assessment, scoping*
- Reviewed third-party AI coding plugins before installing them on the build container; installed two and declined a stale fork of a proxy that would have handled account credentials. *Supply-chain risk, least privilege*

## 2026-10-30

- Chose a side project, [Exposure Check](projects/exposure-check.md): a passive security report for small-business domains. Wrote the spec and a 17-step task list. *Product scoping, security assessment*
- Built an isolated development container with no homelab credentials, plus an automated build loop with tests as the quality gate. *Linux, containers, CI-style automation, least privilege*
- Started this portfolio, with an automated check that blocks any push containing internal addresses or secrets. *Git, OPSEC*

## 2026-10-29

- Built a [pentest lab](projects/pentest-lab.md) on its own VLAN with Kali, DVWA and OWASP Juice Shop. Verified the lab can reach the internet but not the home network. *Network segmentation, firewall policy, Docker*
- Troubleshot lab DHCP with firewall debug and packet captures; worked around it with static addressing. *Network troubleshooting*
- Built a MariaDB [SQL lab](projects/sql-lab.md) with read-only access to sample databases. *Databases, access control*

## 2026-10-25

- Regained admin access to the FortiGate over the serial console. Created a read-only API admin and verified writes are refused. *Firewall administration, incident recovery*
- Removed unused VLANs and policies; moved guest Wi-Fi to an isolated VLAN. *Network security*
- Added disk SMART, scrub and new-device checks to [monitoring](projects/monitoring-and-alerting.md), plus Proxmox and Uptime Kuma alerts. *Monitoring*

## 2026-10-24

- Built a locked-down container for an AI automation agent with [read-only access](projects/least-privilege-automation.md) and a twice-daily health check that alerts my phone. *Automation, least privilege*

## 2026-10-23

- [Rebuilt storage](projects/zfs-storage-recovery.md) as a ZFS mirror, restored all services, and set up nightly backups with retention. *Storage, backup and recovery*
- Set up read-only API access for Proxmox, UniFi and Docker. *Identity and access management*

## 2026-10-22

- Mapped the homelab and found a degraded, non-redundant ZFS pool. Recovered from a storage hang and network outage, and backed up every container. *Incident response*
