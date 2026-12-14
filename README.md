# GoobyDesk-MCP

**Version:** 0.0.2
**Last push:** 2026-12-13

This is a Model Context Protocol (MCP) Server built on the MCP Python SDK, FastMCP.

This enables integration between LLM and GoobyDesk.

## Features

- Connect LLMs with GoobyDesk seamlessly.
- Handle context-aware interactions.
- Extendable via the FastMCP SDK.

## Basic MCP server

The initial server exposes read-only ticket and change-request tools backed by
GoobyDesk's JSON data files. Authentication is intentionally not included while
GoobyDesk authentication is still being developed.

Install dependencies:

```shell
python -m pip install -r requirements.txt
```

Set `GOOBYDESK_DATA_DIR` to GoobyDesk's `prod_data` directory, then run:

```shell
python -m goobydesk_mcp.server
```

Run the focused tests with:

```shell
python -m pytest tests/test_data_store.py
```
