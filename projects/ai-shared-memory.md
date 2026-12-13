# Shared memory for two AI assistants

**Status:** working (2026-12-12)

## Goal

I use one AI assistant for hands-on work on my machines and another for brainstorming, research and second-opinion reviews. They had no shared context, so I kept re-explaining decisions, and that cost time and paid tokens. I wanted one place where both can read what was decided and add to it, without either one leaking sensitive details.

## What I built (with AI assistance)

- **Shared store:** a single SQLite table (`entries`: time, author, kind, project, text, status). Kinds are decision, task, note, idea and question.
- **One small CLI** (Python, standard library only) that both assistants and I use: add, list, search, mark done, and per-project counts. Keeping to one entry point means the rules apply to everyone who writes.
- **Input filter (DLP):** before anything is stored, the CLI refuses IPv4 addresses, MAC addresses, text that assigns a credential value, and common API-key shapes.
- **Least privilege:** the second assistant trusts only the shared folder, not my user profile. The folder sits outside cloud sync, because sync tools can corrupt a live SQLite file. A written role file tells it what it is for and what it must never store.

## Testing

- Planted a fake password and a private IP: both were refused.
- The second assistant, run non-interactively with permission to run only the CLI, read the project history and added its own entry, which then showed up for the first assistant.

## What I learned

- The cheapest place to stop a leak is the write path, so the filter sits in the CLI rather than in each assistant's instructions.
- Giving a tool shell access "only for this command" is a useful middle ground between no tools and full auto-approve.

*Skills: Python, SQLite, data-loss prevention, least privilege, workflow design*
