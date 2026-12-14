"""FastMCP server exposing read-only GoobyDesk data."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from goobydesk_mcp.data_store import GoobyDeskDataError, GoobyDeskDataStore


def _default_data_directory() -> Path:
    return Path(__file__).resolve().parents[2] / "GoobyDesk" / "prod_data"


def _build_store() -> GoobyDeskDataStore:
    configured_directory = os.getenv("GOOBYDESK_DATA_DIR")
    data_directory = (
        Path(configured_directory)
        if configured_directory
        else _default_data_directory()
    )
    return GoobyDeskDataStore(data_directory)


def _error_response(error: Exception) -> dict[str, str]:
    return {"error": str(error)}


mcp = FastMCP("GoobyDesk")
data_store = _build_store()


@mcp.tool()
def goobydesk_status() -> dict[str, Any]:
    """Check whether the configured GoobyDesk data directory is available."""
    return data_store.status()


@mcp.tool()
def list_tickets(status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    """List GoobyDesk tickets, optionally filtered by status."""
    try:
        return data_store.list_tickets(status=status, limit=limit)
    except (GoobyDeskDataError, ValueError) as error:
        return [_error_response(error)]


@mcp.tool()
def get_ticket(ticket_number: str) -> dict[str, Any]:
    """Get one GoobyDesk ticket by ticket number."""
    try:
        ticket = data_store.get_ticket(ticket_number)
    except (GoobyDeskDataError, ValueError) as error:
        return _error_response(error)
    return ticket or {"error": f"Ticket not found: {ticket_number}"}


@mcp.tool()
def list_changes(status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    """List GoobyDesk change requests, optionally filtered by status."""
    try:
        return data_store.list_changes(status=status, limit=limit)
    except (GoobyDeskDataError, ValueError) as error:
        return [_error_response(error)]


@mcp.tool()
def get_change(change_number: str) -> dict[str, Any]:
    """Get one GoobyDesk change request by change number."""
    try:
        change = data_store.get_change(change_number)
    except (GoobyDeskDataError, ValueError) as error:
        return _error_response(error)
    return change or {"error": f"Change not found: {change_number}"}


if __name__ == "__main__":
    mcp.run()
