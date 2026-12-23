"""Server settings read from environment variables."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass

from goobydesk_mcp.api_client import GoobyDeskConfigError, load_base_url

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8001

_HOST_NAME_PATTERN = re.compile(r"[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?")


@dataclass(frozen=True)
class ServerSettings:
    """Settings for one MCP server process.

    Attributes:
        api_base_url: GoobyDesk's address, without the API path.
        host: Address the MCP server listens on.
        port: Port the MCP server listens on.
        allowed_hosts: Extra host names clients may use to reach the server.
    """

    api_base_url: str
    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    allowed_hosts: tuple[str, ...] = ()


def load_settings(environment: Mapping[str, str] | None = None) -> ServerSettings:
    """Return validated settings.

    Args:
        environment: Settings to read. Defaults to ``os.environ``.

    Raises:
        GoobyDeskConfigError: A setting is missing or invalid.
    """
    settings = os.environ if environment is None else environment
    return ServerSettings(
        api_base_url=load_base_url(settings),
        host=settings.get("GOOBYDESK_MCP_HOST", "").strip() or DEFAULT_HOST,
        port=_parse_port(settings.get("GOOBYDESK_MCP_PORT", "")),
        allowed_hosts=_parse_allowed_hosts(
            settings.get("GOOBYDESK_MCP_ALLOWED_HOSTS", "")
        ),
    )


def _parse_port(raw_port: str) -> int:
    if not raw_port.strip():
        return DEFAULT_PORT
    try:
        port = int(raw_port)
    except ValueError:
        port = 0
    if not 1 <= port <= 65535:
        raise GoobyDeskConfigError(
            "GOOBYDESK_MCP_PORT must be a number between 1 and 65535."
        )
    return port


def _parse_allowed_hosts(raw_hosts: str) -> tuple[str, ...]:
    host_names = tuple(
        host_name.strip() for host_name in raw_hosts.split(",") if host_name.strip()
    )
    if any(_HOST_NAME_PATTERN.fullmatch(host_name) is None for host_name in host_names):
        raise GoobyDeskConfigError(
            "GOOBYDESK_MCP_ALLOWED_HOSTS must be a comma-separated list of host "
            "names, without schemes, ports, or wildcards."
        )
    return host_names
