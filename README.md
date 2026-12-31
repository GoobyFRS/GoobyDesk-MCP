# GoobyDesk-MCP

**Version:** 0.0.6
**Last push:** 2026-12-30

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

## Production deployment

GoobyDesk-MCP can run as a systemd service on the same Linux host as GoobyDesk.
It needs Python 3.10 or newer.

1. Install the service. Replace `runner-user` with the account that runs the
   GitHub Actions runner.

   ```shell
   sudo git clone https://github.com/GoobyFRS/GoobyDesk-MCP.git /var/www/GoobyDesk-MCP
   sudo bash /var/www/GoobyDesk-MCP/helper_scripts/first_time_setup.sh runner-user
   ```

2. Check the settings in `/etc/goobydesk-mcp.env`. If GoobyDesk uses port 8000,
   change `GOOBYDESK_API_BASE_URL`. After any change, run
   `sudo systemctl restart goobydesk-mcp`.
3. Register a self-hosted runner for this repository on the host. GoobyDesk's
   runner cannot be shared, because it belongs to the GoobyDesk repository. Install
   the second runner in its own folder.
4. In this repository's Actions settings, require approval for all external
   contributors. Otherwise a pull request from a fork could run code on the host.

To deploy the latest `main`, run the **Production Deployment** workflow from the
Actions tab. If the new version does not start, the script restores the previous
one and the workflow fails.

The deploy command is a copy at `/usr/local/sbin/goobydesk-mcp-deploy`. When
`helper_scripts/deploy_production.sh` changes, deploy, then run the setup script
again to update it.

## Tests

Run the tests with:

```shell
python -m pytest
```
