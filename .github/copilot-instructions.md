# Copilot instructions

## Repository status

This repository contains a Python FastMCP server. It exposes tools over HTTP to
read tickets and changes and to create and assign tickets, backed by GoobyDesk's
authenticated API. Each user sends their own GoobyDesk API key.

## Build, test, and lint

Install dependencies with:

```shell
python -m pip install -r requirements-dev.txt
```

`requirements.txt` holds only what the server needs in production.

Set `GOOBYDESK_API_BASE_URL` to GoobyDesk's address, then run:

```shell
python -m goobydesk_mcp.server
```

`README.md` lists the optional settings. There is no API key setting.

GoobyDesk listens on TCP port 5200. This server listens on TCP port 5201 by
default.

Run all tests with:

```shell
python -m pytest
```

Run a single test with:

```shell
python -m pytest tests/test_server.py::test_exposes_only_the_expected_tools
```

No lint command is configured.

## Architecture

- `goobydesk_mcp/server.py` owns the HTTP application, the bearer-key check, and
  the MCP tools.
- `goobydesk_mcp/api_client.py` sends requests to GoobyDesk's
  `/mcp-api/v1/` routes and validates responses.
- `goobydesk_mcp/config.py` reads and validates environment settings.
- `examples/` holds the systemd service and Caddyfile used by the README's
  deployment steps. Keep them in step with the README and `config.py`.

Do not import the sibling Flask application or read its data files. API keys
are passed per call; never store, cache, or share them between requests.

## Repository-specific conventions

- Treat `README.md` as the current source of truth for the project's public
  purpose and feature claims.
- The repository uses Python 3 and FastMCP from the MCP SDK. Keep the SDK on
  the 1.x line (`mcp[cli]>=1.30,<2`) unless the server API is deliberately
  migrated.
- `create_ticket` and `assign_ticket` are the only write tools. Do not add others
  without an approved plan issue, and never retry a write. Follow issue #3 for
  the approved bearer-authenticated HTTP integration; do not add authentication
  bypasses or commit API keys.
- The HTTP client validates upstream responses and raises `GoobyDeskApiError`
  with messages that are safe to show users. Keep keys and upstream text out of
  errors and logs.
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
- Change GoobyDesk data only through its API, and only to create and
  assign tickets.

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
