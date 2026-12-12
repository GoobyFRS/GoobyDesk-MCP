# Copilot instructions

## Repository status

This repository contains a Python FastMCP server that reads GoobyDesk's
JSON-backed production data. The implementation is intentionally read-only and
does not provide authentication while authentication is being developed in
GoobyDesk.

## Build, test, and lint

Install dependencies with:

```shell
python -m pip install -r requirements.txt
```

Run the server with `GOOBYDESK_DATA_DIR` pointing to GoobyDesk's `prod_data`
directory:

```shell
python -m goobydesk_mcp.server
```

Run all tests with:

```shell
python -m pytest
```

Run the focused data-store tests with:

```shell
python -m pytest tests/test_data_store.py
```

No lint command is configured.

## Architecture

`goobydesk_mcp/server.py` owns the FastMCP application and exposes read-only
tools. `goobydesk_mcp/data_store.py` is the integration boundary: it reads and
validates GoobyDesk's `tickets.json` and `changes.json` files without importing
the sibling Flask application or modifying its data.

Keep MCP-facing behavior in `server.py` and GoobyDesk file-format handling in
`data_store.py`. Configure the sibling application's data location with
`GOOBYDESK_DATA_DIR`; the default assumes adjacent `GoobyDesk` and
`GoobyDesk-MCP` checkouts.

## Repository-specific conventions

- Treat `README.md` as the current source of truth for the project's public
  purpose and feature claims.
- The repository uses Python 3 and FastMCP from the MCP SDK. Keep the SDK on
  the 1.x line (`mcp[cli]>=1.0,<2`) unless the server API is deliberately
  migrated.
- The integration is read-only. Do not add write tools or authentication
  behavior without an explicit design change.
- GoobyDesk records are JSON objects stored in lists. Preserve explicit
  validation and clear `GoobyDeskDataError` failures for missing, malformed, or
  incorrectly shaped files.
- The repository is Python-oriented: `.gitignore` already excludes Python
  environments, caches, bytecode, packaging output, and common Python tooling
  artifacts.
- `.github/agents/caveman-mode.agent.md` is the repository's custom agent for
  terse responses. Preserve that guidance; this file should contain repository
  guidance, not duplicate its terse-output rules.
- Before making code changes, create or update a GitHub planning issue with
  appropriate labels and explicit expected outcomes or acceptance criteria.
- Preserve unrelated worktree changes, especially documentation edits, when
  updating repository guidance.
