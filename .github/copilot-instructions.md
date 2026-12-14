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

## Implementation conventions

- Prefer simplicity, maintainability, security, readability, production-quality
  code, and documented public APIs.
- Use `snake_case` for variables and functions, `SCREAMING_SNAKE_CASE` for
  constants, `PascalCase` for classes, and a leading underscore for private or
  internal names.
- Use descriptive names, explicit return type hints, and explicit `None`
  handling. Do not allow `None` to propagate silently.
- Keep nesting at four levels or fewer. Use early returns, guard clauses, and
  extracted helpers to keep control flow flat and traceable.
- Avoid unnecessary module-level mutable state and global application state.
  Favor composition, pure functions, and local variables where practical.
- Declare variables close to first use. Do not use arbitrary single-character
  variable names except `_` for intentionally ignored values.
- Every loop must have a deterministic, verifiable upper bound unless it is a
  long-running service worker with explicit cancellation or timeout handling.
- Do not use recursion in production code. Prefer iteration; if recursion is
  unavoidable, enforce an explicit depth limit.
- Use async only when it materially improves I/O scalability, concurrency, or
  responsiveness.

## Security and logging

- Never hardcode secrets. Use environment variables for secrets and
  environment-specific configuration.
- Validate inputs and file formats before use.
- Prefer structured logging where practical. Include useful context and
  identifiers, but never log secrets, credentials, or sensitive data.
- Keep the integration read-only and do not modify sibling application data.

## Python documentation

- Public Python modules, functions, and classes require concise Google-style
  docstrings.
- Include `Args:`, `Returns:`, and `Raises:` sections where applicable.
  Include type information in the docstring when it is not clear from the
  signature.

## Repository workflow

- Create a focused feature or fix branch for normal changes.
- Create or update a Change Plan issue before code or configuration changes.
- Make and validate only the issue's scoped work.
- Open a pull request into `main`; do not commit normal changes directly to
  `main`.
- Use the repository PR template to document the change, issue linkage,
  acceptance criteria coverage, validation, and AI-generated changes.
