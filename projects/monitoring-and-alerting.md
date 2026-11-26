# Monitoring and alerting

**Dates:** 2026-10-24 to 2026-10-25

## Goal

Find out about problems from my phone before they become outages, without opening anything to the internet.

## What I built

- **Twice-daily health check** (08:00 and 20:00) covering:
  - Hypervisor, container and VM status
  - ZFS pool health and last scrub
  - Disk SMART status and SSD wear
  - Backup job results
  - **New device detection:** compares connected network clients against an approved list and flags unknown MAC addresses
- **Push alerts with ntfy:** anything that isn't "OK" goes to my phone. Reports are kept for 30 days.
- **Proxmox notifications** go to the same ntfy topic through a webhook, filtered to warnings and errors.
- **Uptime Kuma** monitors for the main services.

## Security choices

- The health check is a **fixed, read-only script**. The automation agent may run that script and nothing else, and it can't read the file that holds the API keys (see [Least-privilege automation](least-privilege-automation.md)).
- Approving a new device is a deliberate manual step with its own script.

## Known gap

Uptime Kuma runs on the same server it monitors. An external "dead man's switch" is on the to-do list.

## Self-hosted notifications for private content (2026-11-08)

The daily briefing contains email subjects and my schedule, so it shouldn't pass through a public notification service. I self-hosted ntfy in Docker with login required and deny-all by default. The phone account can only read, and the agent's token can only post, both limited to one topic. I tested that anonymous posts and reads by the posting token are refused. Problem alerts stay on the public service on purpose: they must still arrive when the server itself is down, and they contain nothing private. If the home server rejects the briefing, a content-free fallback notice goes out instead.

## Moving routine checks off the AI agent (2026-11-26)

Running the health check, briefing, inbox watch and job search through an AI agent was using up my AI budget on work that doesn't need judgement. I replaced all four with plain Python scripts on the same schedule:

- **Health check:** fixed rules over the same read-only snapshot (pool state and errors, scrub age, SMART and wear, storage use, expected container states, backup age, network devices). It alerts when the set of problems changes, with a daily reminder while one lasts, and reports each new network client once.
- **Briefing and inbox/calendar watch:** read-only IMAP (mailbox opened with EXAMINE) and secret iCal feeds, with bank alert emails parsed by pattern. With no language model reading email, there is no prompt-injection path at all.
- **Job search:** keyword and location filters over employers' public job-board APIs. It finds candidates; I judge the fit.

The old agent jobs are paused, not deleted, and every replacement was dry-run before it was scheduled.
