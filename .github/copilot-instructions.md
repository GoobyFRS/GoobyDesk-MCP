# Copilot instructions

## Repository status

This repository contains a Python FastMCP server. The current implementation
reads GoobyDesk's JSON-backed production data directly and exposes read-only
ticket and change tools. Open issue #3 tracks replacing that integration with
GoobyDesk's authenticated HTTP API. The target server remains read-only and
uses an API key from the environment.

## Build, test, and lint

Install dependencies with:

```shell
python -m pip install -r requirements.txt
```

The current implementation uses `GOOBYDESK_DATA_DIR` pointing to GoobyDesk's
`prod_data` directory:

```shell
python -m goobydesk_mcp.server
```

The HTTP integration planned in issue #3 will instead use
`GOOBYDESK_API_BASE_URL` and `GOOBYDESK_API_KEY`.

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
tools. The current `goobydesk_mcp/data_store.py` reads and validates
GoobyDesk's `tickets.json` and `changes.json` files without importing the
sibling Flask application or modifying its data.

Issue #3 changes the target integration boundary to a small HTTP client for
GoobyDesk API v1. Keep MCP-facing behavior in `server.py`; do not import the
sibling Flask application. During the migration, keep implementation and
documentation explicit about whether a path uses the current JSON store or
the target HTTP API.

## Repository-specific conventions

- Treat `README.md` as the current source of truth for the project's public
  purpose and feature claims.
- The repository uses Python 3 and FastMCP from the MCP SDK. Keep the SDK on
  the 1.x line (`mcp[cli]>=1.0,<2`) unless the server API is deliberately
  migrated.
- The integration is read-only. Do not add write tools. Follow issue #3 for the
  approved bearer-authenticated HTTP integration; do not add authentication
  bypasses or commit API keys.
- The current JSON data store reads list-of-object records and reports clear
  `GoobyDeskDataError` failures. Retain this behavior only while that adapter is
  in use; the planned HTTP client must validate upstream responses explicitly.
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

## Repository model agents

- Use `/agent plan-sonnet` to draft or update implementation plans. This
  project agent is pinned to Claude Sonnet 5.5 and does not implement code.
- Use `/agent implement-haiku` to implement an approved, scoped phase. This
  project agent is pinned to Claude Haiku 5.5 and must validate its changes.
- Agent model pins apply only when the corresponding custom agent is selected;
  these instructions do not change the active session model or built-in `/plan`
  model.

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
