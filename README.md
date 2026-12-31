# GoobyDesk-MCP

**Version:** 0.0.6
**Last push:** 2026-12-31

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

GoobyDesk v1.1.37 or newer is required.

Ticket and change tools need a key whose owner has the ITSM technician, manager,
or admin role. `goobydesk_status` works with any valid key. Keys stop working when
the owner's account is locked or terminated.

Install dependencies:

```shell
python -m pip install -r requirements.txt
```

Set `GOOBYDESK_API_BASE_URL`, then run:

```shell
export GOOBYDESK_API_BASE_URL="https://goobydesk.example.com"
python -m goobydesk_mcp.server
```

If GoobyDesk runs on the same machine, use `http://127.0.0.1:5200` instead.
GoobyDesk installations made before v1.1.50 use port 8000 unless they were moved.

The server listens at `http://127.0.0.1:5201/mcp`. Clients must send
`Authorization: Bearer <GoobyDesk API key>`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `GOOBYDESK_API_BASE_URL` | Required | GoobyDesk address. Must use HTTPS unless it is localhost. |
| `GOOBYDESK_MCP_HOST` | `127.0.0.1` | Address to listen on. |
| `GOOBYDESK_MCP_PORT` | `5201` | Port to listen on. |
| `GOOBYDESK_MCP_ALLOWED_HOSTS` | None | Comma-separated host names clients use, such as a proxy's name. Localhost always works. |

### Upgrading from port 8001

The default port was 8001 before this change. If you did not set
`GOOBYDESK_MCP_PORT`, update your MCP clients, reverse proxy, and firewall rules
to use 5201. To keep the old port, set `GOOBYDESK_MCP_PORT=8001`.

### Network security

The server does not provide TLS. Put it behind a TLS proxy or Tailscale before
other machines connect, because clients send API keys with every request.

## Deploy with Caddy

This setup runs beside GoobyDesk on one server and shares its host name. Users
connect through Caddy at `https://goobydesk.example.com/mcp`. Replace that host
name with yours throughout.

GoobyDesk-MCP talks to GoobyDesk directly at `http://127.0.0.1:5200`, the address
GoobyDesk's installer uses. If your GoobyDesk still uses port 8000, change 5200
to 8000 in both example files. If its service listens only on a Unix socket, add
`--bind 127.0.0.1:5200` to its Gunicorn command and restart it.

1. Install the server:

   ```shell
   sudo git clone https://github.com/GoobyFRS/GoobyDesk-MCP.git /opt/GoobyDesk-MCP
   cd /opt/GoobyDesk-MCP
   sudo python3 -m venv venv
   sudo venv/bin/python -m pip install -r requirements.txt
   ```

2. Copy [`examples/goobydesk-mcp.service`](examples/goobydesk-mcp.service) to
   `/etc/systemd/system/`, set your host name in it, then start it:

   ```shell
   sudo systemctl daemon-reload
   sudo systemctl enable --now goobydesk-mcp
   ```

3. Add the `/mcp` route from [`examples/Caddyfile`](examples/Caddyfile) to your
   GoobyDesk site, then reload Caddy:

   ```shell
   sudo caddy validate --config /etc/caddy/Caddyfile
   sudo systemctl reload caddy
   ```

4. Check the route. Without a key, it should answer `401`:

   ```shell
   curl -s -o /dev/null -w "%{http_code}\n" https://goobydesk.example.com/mcp
   ```

Caddy hides `Authorization` headers in its access logs by default. Do not enable
its `log_credentials` option, which would log users' API keys.

## Connect Claude Code

1. Create an API key on your GoobyDesk profile page. Reading tickets and changes
   requires the ITSM technician, manager, or admin role.
2. Set the key as `GOOBYDESK_API_KEY` in the environment that starts Claude Code.
   Do not commit it.
3. Add the server. Keep the single quotes, so the configuration stores the
   variable name instead of your key:

   ```shell
   claude mcp add --scope user --transport http goobydesk \
     https://goobydesk.example.com/mcp \
     --header 'Authorization: Bearer ${GOOBYDESK_API_KEY}'
   ```

4. Run `claude mcp list`. It should show `goobydesk` as connected. Then ask
   Claude to check the GoobyDesk status.

Being connected does not prove the key works. `goobydesk_status` does.

## Tools

| Tool | Returns |
| --- | --- |
| `goobydesk_status` | Reachability, plus your key's roles and expiry |
| `list_tickets` | Ticket summaries, newest first, without requestor emails |
| `get_ticket` | One full ticket, by ticket number |
| `list_changes` | Change request summaries, newest first |
| `get_change` | One full change request, by change number |

List tools accept `status`, `limit` (1-100, default 50), and `offset`. When
`total` is larger than `offset` plus `count`, raise `offset` to read older
records.

The server cannot write to GoobyDesk. It does not expose customer, HR, service,
or API-key records.

## Troubleshooting

| Problem | Likely cause |
| --- | --- |
| HTTP 401 | The key is missing or malformed. Check `GOOBYDESK_API_KEY`. |
| HTTP 421 | The host name is not in `GOOBYDESK_MCP_ALLOWED_HOSTS`. |
| HTTP 403 | The request came from a browser page, which is not supported. |
| HTTP 502 from Caddy | The MCP server is not running. Check `journalctl -u goobydesk-mcp`. |
| "rejected the API key" | The key is invalid, expired, or revoked, or the account is locked. |
| "lacks the role" | The account needs the ITSM technician, manager, or admin role. |
| "could not be reached" | `GOOBYDESK_API_BASE_URL` is wrong, or GoobyDesk is down. |
| "MCP API was not found" | The base URL is wrong, or GoobyDesk is older than v1.1.36. |
| "Upgrade GoobyDesk" | Listing needs GoobyDesk v1.1.37 or newer. |

## Tests

Run the tests with:

```shell
python -m pytest
```
