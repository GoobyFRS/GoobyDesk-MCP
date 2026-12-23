"""Tests for environment-based server settings."""

import pytest

from goobydesk_mcp import server
from goobydesk_mcp.api_client import GoobyDeskConfigError
from goobydesk_mcp.config import ServerSettings, load_settings

BASE_SETTINGS = {"GOOBYDESK_API_BASE_URL": "https://desk.example.com"}


def test_defaults_listen_on_this_machine_only():
    assert load_settings(BASE_SETTINGS) == ServerSettings(
        api_base_url="https://desk.example.com",
        host="127.0.0.1",
        port=8001,
        allowed_hosts=(),
    )


def test_reads_all_settings():
    settings = load_settings(
        BASE_SETTINGS
        | {
            "GOOBYDESK_MCP_HOST": "0.0.0.0",
            "GOOBYDESK_MCP_PORT": "9000",
            "GOOBYDESK_MCP_ALLOWED_HOSTS": "mcp.example.com, 10.0.0.5,",
        }
    )

    assert (settings.host, settings.port) == ("0.0.0.0", 9000)
    assert settings.allowed_hosts == ("mcp.example.com", "10.0.0.5")


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("GOOBYDESK_MCP_PORT", "abc"),
        ("GOOBYDESK_MCP_PORT", "0"),
        ("GOOBYDESK_MCP_PORT", "65536"),
        ("GOOBYDESK_MCP_ALLOWED_HOSTS", "*"),
        ("GOOBYDESK_MCP_ALLOWED_HOSTS", "https://mcp.example.com"),
        ("GOOBYDESK_MCP_ALLOWED_HOSTS", "mcp.example.com:443"),
    ],
)
def test_rejects_invalid_settings(name, value):
    with pytest.raises(GoobyDeskConfigError, match=name):
        load_settings(BASE_SETTINGS | {name: value})


@pytest.mark.parametrize(
    ("base_url", "message"),
    [(None, "is not set"), ("http://desk.example.com", "must use https")],
)
def test_startup_stops_on_unsafe_configuration(monkeypatch, base_url, message):
    monkeypatch.delenv("GOOBYDESK_API_BASE_URL", raising=False)
    if base_url is not None:
        monkeypatch.setenv("GOOBYDESK_API_BASE_URL", base_url)
    monkeypatch.setattr(
        server.uvicorn, "run", lambda *args, **kwargs: pytest.fail("server started")
    )

    with pytest.raises(SystemExit, match=message):
        server.main()
