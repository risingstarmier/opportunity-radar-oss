---
name: opportunity-radar
description: Install or query a local Opportunity Radar instance, manage sources, and connect supported MCP clients.
---

# Opportunity Radar

Use the existing project directory and local data when available. Read [installation instructions](../../INSTALL_FOR_AI.md) and [data handling](../../docs/privacy.md) before configuring a new instance.

- Check `http://127.0.0.1:8010/api/v1/health` before starting a second server.
- For local queries run `uv run --locked opp-radar search "keyword" --limit 10`. Cite the original announcement for each application deadline.
- Inspect available sources with `uv run --locked opp-radar packs` or `uv run --locked opp-radar sources`.
- Use `uv run --locked opp-radar doctor` for diagnostics and `uv run --locked opp-radar backup` to create a local snapshot when requested.
- Keep private notes, credentials and backups local. Use external services, send notifications and replace or delete data only within the user's requested scope.
