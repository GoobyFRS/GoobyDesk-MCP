# GoobyDesk-MCP

**Version:** 0.0.5
**Last push:** 2026-12-23

This is a Model Context Protocol (MCP) Server built on the MCP Python SDK, FastMCP.

This enables integration between LLM and GoobyDesk.

## Features

- Connect LLMs with GoobyDesk seamlessly.
- Handle context-aware interactions.
- Extendable via the FastMCP SDK.

## Server

A small HTTP server exposes read-only ticket and change-request tools backed by
GoobyDesk's API. Each user connects with their own GoobyDesk API key. The server
forwards the key and never stores it. GoobyDesk enforces roles and key expiry.

Tools: `goobydesk_status`, `list_tickets`, `get_ticket`, `list_changes`, and
`get_change`. Listing requires GoobyDesk v1.1.37 or newer.

Install dependencies:

```shell
python -m pip install -r requirements.txt
```

Set `GOOBYDESK_API_BASE_URL`, then run:

```shell
export GOOBYDESK_API_BASE_URL="https://goobydesk.example.com"
python -m goobydesk_mcp.server
```

The server listens at `http://127.0.0.1:8001/mcp`. Clients must send
`Authorization: Bearer <GoobyDesk API key>`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `GOOBYDESK_API_BASE_URL` | Required | GoobyDesk address. Must use HTTPS unless it is localhost. |
| `GOOBYDESK_MCP_HOST` | `127.0.0.1` | Address to listen on. |
| `GOOBYDESK_MCP_PORT` | `8001` | Port to listen on. |
| `GOOBYDESK_MCP_ALLOWED_HOSTS` | None | Comma-separated host names clients use, such as a proxy's name. Localhost always works. |

The server does not provide TLS. Put it behind a TLS proxy or Tailscale before
other machines connect, because clients send API keys with every request.

Run the tests with:

```shell
python -m pytest
```
