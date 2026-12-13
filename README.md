# Owen Johnson: Homelab and Security Portfolio

I work in cybersecurity and I'm studying for a bachelor's in cybersecurity. This repo is a running record of what I build, break and fix in my homelab: real infrastructure, real incidents, and the security decisions behind them.

Everything here is written from my own lab notes. Details like addresses, network names and credentials are redacted on purpose.

## Skills shown here

| Area | What I've done | Where |
|---|---|---|
| Virtualization | Run a Proxmox VE host with containers and VMs; backup, restore and rebuild | [Homelab infrastructure](projects/homelab-infrastructure.md) |
| Storage and recovery | Recovered from a degraded ZFS pool and rebuilt it as a mirror with no data loss | [ZFS recovery](projects/zfs-storage-recovery.md) |
| Network security | FortiGate recovery over the serial console, VLAN segmentation, firewall policy cleanup | [Firewall and segmentation](projects/firewall-and-segmentation.md) |
| Monitoring | Twice-daily health checks, disk health, rogue device detection, phone alerts | [Monitoring and alerting](projects/monitoring-and-alerting.md) |
| Least privilege | Read-only API access for an automation agent across 4 platforms, verified by testing writes | [Least-privilege automation](projects/least-privilege-automation.md) |
| Offensive security | Isolated pentest lab with Kali, DVWA and OWASP Juice Shop, with isolation tested | [Pentest lab](projects/pentest-lab.md) |
| Databases | MariaDB server with role-separated accounts for SQL practice | [SQL lab](projects/sql-lab.md) |
| Development | Passive domain security scanner for small businesses (prototype) | [Exposure Check](projects/exposure-check.md) |
| Secure app design | Trading coach bot: human-approved orders, VPN-only app, least-privilege services | [Trading coach bot](projects/trading-coach.md) |

## Code

Selected source from these projects is in [code/](code/).

## Recent activity

See the full [activity log](LOG.md).

- **2026-12-12:** Linked two AI assistants through a shared SQLite memory with a secrets filter, and built a clip cutter that turns a 44-minute video into 10 face-tracked vertical clips in about 2.5 minutes.
- **2026-12-10:** Traced a trading bot's missing alerts to a price request that never included the current day, and made it report when it can't see data.
- **2026-12-03:** Debugged a silent trading-bot scanner by simulating a delayed price feed, and cut inbox alerts from ~30 a day to ~3 with tested triage rules.
- **2026-12-01:** Built a trading coach bot with explained practice setups and human-approved real orders, isolated behind a VPN with least-privilege services.
- **2026-11-26:** Swapped scheduled AI-agent jobs for plain Python scripts (rule-based health check, IMAP/iCal briefing), cutting routine AI cost to zero.
- **2026-11-12:** Added an independent AI reviewer to the unattended build loop (builder and reviewer take turns), and shut down unused containers to cut attack surface.
- **2026-11-12:** Designed Book Watch, a crypto order-book anomaly monitor (alerts only), and set it up for an unattended build.
- **2026-11-12:** Made the unattended build loop wait out usage limits and resume, and moved a daily web-research job to the server agent with web-only tools.
- **2026-11-08:** Self-hosted push notifications (login required, least-privilege accounts) so private briefings stay on the home network.
- **2026-11-08:** Added a 6am calendar and email briefing to the monitoring agent, locked to read-only tools to defend against prompt injection.
- **2026-11-02:** Rendered the first shot of a GPU 3D shot library in Blender (scripted, volumetric atmosphere).
- **2026-11-02:** Added CPU-rendered 3D and a NASA public-domain footage pipeline to the video template; fixed an out-of-memory render crash.
- **2026-11-01:** Rebuilt the video template as a data-driven animated descent with a live instrument HUD; fact-checked the first script.
- **2026-11-01:** Started a self-hosted video pipeline: local speech-to-text, a React video template for long videos and shorts, and a self-hosted scheduler.
- **2026-11-01:** Security-reviewed Exposure Check: fixed an SSRF gap and four DoS/injection issues, added type checking and a coverage gate, and made it deploy-ready behind a reverse proxy.
- **2026-10-31:** Scoped Exposure Check's HTTPS checks and reviewed third-party dev plugins for supply-chain risk before installing.
- **2026-10-30:** Started Exposure Check, a passive security report for small-business domains, on an isolated build container.
- **2026-10-29:** Built an isolated pentest lab on its own VLAN; verified the lab can't reach the home network.
- **2026-10-29:** Built a MariaDB server for SQL coursework with least-privilege accounts.
- **2026-10-25:** Regained admin access to a locked-out FortiGate over the serial console and cleaned up the VLAN layout.
- **2026-10-23:** Rebuilt failing ZFS storage as a mirror and set up automated, tested backups.



## Next steps

Next in the lab: Metasploitable and VulnHub targets, a vulnerability scan of the home network, and an Active Directory attack and detection lab.
