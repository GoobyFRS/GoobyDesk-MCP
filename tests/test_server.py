"""Tests for the MCP HTTP server, using mocked GoobyDesk responses."""

import asyncio
import json
import logging

import httpx
import pytest

from goobydesk_mcp.api_client import GoobyDeskApiClient
from goobydesk_mcp.config import ServerSettings
from goobydesk_mcp.server import create_app

BASE_URL = "https://desk.example.com"
API_KEY = f"gdk_{'a' * 12}_{'B' * 43}"
OTHER_KEY = f"gdk_{'c' * 12}_{'D' * 43}"
TICKET = {
    "ticket_number": "TKT-2026-0001",
    "ticket_subject": "Printer",
    "ticket_status": "open",
    "ticket_body": "It is on fire",
    "requestor_name": "Mom",
    "requestor_email": "mom@example.com",
    "ticket_worknotes": ["private note"],
}
CHANGE = {
    "change_number": "CHG-2026-0001",
    "change_short_description": "Patch",
    "change_status": "draft",
    "implement_plan": "apt upgrade",
}
NEW_TICKET = {"subject": "Printer", "description": "It is on fire"}


def goobydesk(request):
    """Answer like GoobyDesk's API."""
    path = request.url.path.removeprefix("/mcp-api/v1")
    page = {
        "total": 5,
        "offset": int(request.url.params.get("offset", 0)),
    }
    responses = {
        "/me": {
            "username": "alice",
            "employee_uuid": "uuid-1",
            "key_id": "a" * 12,
            "roles": ["itsm_technician"],
            "expires_at": "2099-01-01T00:00:00Z",
        },
        "/tickets": {"tickets": [TICKET], **page},
        "/tickets/TKT-2026-0001": {"ticket": TICKET},
        "/changes": {"changes": [CHANGE], **page},
        "/changes/CHG-2026-0001": {"change": CHANGE},
    }
    if path not in responses:
        return httpx.Response(404, json={"error": "Ticket not found"})
    return httpx.Response(200, json=responses[path])


def run_with_server(scenario, handler=goobydesk, allowed_hosts=()):
    """Run ``scenario(http_client)`` against an in-memory MCP server."""

    async def run():
        app = create_app(
            ServerSettings(api_base_url=BASE_URL, allowed_hosts=allowed_hosts),
            GoobyDeskApiClient(BASE_URL, transport=httpx.MockTransport(handler)),
        )
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://localhost:5201",
            ) as http_client,
        ):
            return await scenario(http_client)

    return asyncio.run(run())


async def post(http_client, method, params=None, headers=None):
    request_headers = {
        "Accept": "application/json, text/event-stream",
        "Authorization": f"Bearer {API_KEY}",
    }
    return await http_client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
        headers=request_headers | (headers or {}),
    )


def call_tool(name, arguments=None, handler=goobydesk):
    async def scenario(http_client):
        return await post(
            http_client, "tools/call", {"name": name, "arguments": arguments or {}}
        )

    response = run_with_server(scenario, handler)
    assert response.status_code == 200
    return response.json()["result"]


def read_result(result):
    assert not result.get("isError"), result
    return json.loads(result["content"][0]["text"])


def test_exposes_only_the_expected_tools():
    response = run_with_server(lambda http_client: post(http_client, "tools/list"))
    tools = {tool["name"]: tool for tool in response.json()["result"]["tools"]}

    assert set(tools) == {
        "goobydesk_status",
        "list_tickets",
        "get_ticket",
        "create_ticket",
        "list_changes",
        "get_change",
    }
    for name, tool in tools.items():
        assert tool["annotations"]["readOnlyHint"] is (name != "create_ticket")
        assert "context" not in tool["inputSchema"]["properties"]
        if name not in {"goobydesk_status", "create_ticket"}:
            assert "untrusted" in tool["description"]


def test_status_reports_only_reachability_roles_and_expiry():
    assert read_result(call_tool("goobydesk_status")) == {
        "reachable": True,
        "roles": ["itsm_technician"],
        "key_expires_at": "2099-01-01T00:00:00Z",
    }


def test_ticket_list_returns_summaries_without_emails():
    requests = []

    def handler(request):
        requests.append(request)
        return goobydesk(request)

    result = call_tool(
        "list_tickets", {"status": "open", "limit": 1, "offset": 2}, handler
    )

    assert read_result(result) == {
        "tickets": [
            {
                "ticket_number": "TKT-2026-0001",
                "ticket_subject": "Printer",
                "ticket_status": "open",
                "requestor_name": "Mom",
            }
        ],
        "count": 1,
        "total": 5,
        "limit": 1,
        "offset": 2,
    }
    assert "mom@example.com" not in json.dumps(result)
    assert dict(requests[0].url.params) == {
        "status": "open",
        "limit": "1",
        "offset": "2",
    }


def test_create_ticket_sends_defaults_once_and_returns_a_summary():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(201, json={"ticket": TICKET})

    result = call_tool("create_ticket", NEW_TICKET, handler)

    assert read_result(result) == {
        "ticket_number": "TKT-2026-0001",
        "ticket_subject": "Printer",
        "ticket_status": "open",
        "requestor_name": "Mom",
    }
    assert len(requests) == 1
    assert (requests[0].method, requests[0].url.path) == (
        "POST",
        "/mcp-api/v1/tickets",
    )
    assert requests[0].headers["Authorization"] == f"Bearer {API_KEY}"
    assert json.loads(requests[0].content) == {
        "ticket_subject": "Printer",
        "ticket_body": "It is on fire",
        "ticket_impact": "low",
        "ticket_urgency": "low",
        "request_type": "Request",
    }


def test_create_ticket_trims_text_and_keeps_line_breaks():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(201, json={"ticket": TICKET})

    arguments = {"subject": f" {'x' * 48} ", "description": "\nOne\r\n\tTwo\n"}
    read_result(call_tool("create_ticket", arguments, handler))

    sent = json.loads(requests[0].content)
    assert sent["ticket_subject"] == "x" * 48
    assert sent["ticket_body"] == "One\r\n\tTwo"


def test_create_ticket_for_someone_else():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(201, json={"ticket": TICKET})

    requestor = {"requestor_name": "Mom", "requestor_email": "mom@example.com"}
    read_result(call_tool("create_ticket", NEW_TICKET | requestor, handler))

    assert json.loads(requests[0].content).items() >= requestor.items()


def test_change_list_returns_summaries():
    page = read_result(call_tool("list_changes"))

    assert page["changes"] == [
        {
            "change_number": "CHG-2026-0001",
            "change_short_description": "Patch",
            "change_status": "draft",
        }
    ]
    assert (page["limit"], page["offset"]) == (50, 0)


def test_detail_tools_return_full_records():
    ticket = call_tool("get_ticket", {"ticket_number": "TKT-2026-0001"})
    change = call_tool("get_change", {"change_number": "CHG-2026-0001"})

    assert read_result(ticket) == TICKET
    assert read_result(change) == CHANGE


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("list_tickets", {"limit": 0}),
        ("list_tickets", {"limit": 101}),
        ("list_changes", {"offset": -1}),
        ("list_changes", {"status": " "}),
        ("get_ticket", {"ticket_number": "../me"}),
        ("create_ticket", {"subject": "Printer"}),
        ("create_ticket", {**NEW_TICKET, "subject": "x" * 49}),
        ("create_ticket", {**NEW_TICKET, "description": "x" * 513}),
        ("create_ticket", {**NEW_TICKET, "subject": "      "}),
        ("create_ticket", {**NEW_TICKET, "subject": "Printer\nBcc: x"}),
        ("create_ticket", {**NEW_TICKET, "description": "      "}),
        ("create_ticket", {**NEW_TICKET, "description": "null \x00 byte"}),
        ("create_ticket", {**NEW_TICKET, "impact": "extreme"}),
        (
            "create_ticket",
            {**NEW_TICKET, "requestor_name": "Sam", "requestor_email": "not-an-email"},
        ),
        ("create_ticket", {**NEW_TICKET, "requestor_name": "Sam"}),
        ("create_ticket", {**NEW_TICKET, "requestor_email": "sam@example.com"}),
    ],
)
def test_invalid_arguments_are_tool_errors(name, arguments):
    result = call_tool(
        name, arguments, lambda request: pytest.fail("no request should be sent")
    )

    assert result["isError"] is True


@pytest.mark.parametrize(
    ("handler", "message"),
    [
        (lambda request: httpx.Response(401), "rejected the API key"),
        (lambda request: httpx.Response(403), "lacks the role"),
        (lambda request: httpx.Response(500, text="Traceback"), "HTTP 500"),
        (lambda request: httpx.Response(200, text="<html>"), "unexpected format"),
    ],
)
def test_goobydesk_failures_are_safe_tool_errors(handler, message):
    result = call_tool("list_tickets", handler=handler)

    assert result["isError"] is True
    assert message in result["content"][0]["text"]
    assert "Traceback" not in json.dumps(result)
    assert API_KEY not in json.dumps(result)


def test_missing_record_is_a_tool_error():
    result = call_tool("get_ticket", {"ticket_number": "TKT-9"})

    assert result["isError"] is True
    assert "no record" in result["content"][0]["text"]


@pytest.mark.parametrize(
    "authorization",
    ["", "Bearer", "Bearer wrong", f"Basic {API_KEY}", API_KEY, f"Bearer {API_KEY}x"],
)
def test_missing_or_malformed_keys_get_401(authorization):
    async def scenario(http_client):
        return await post(
            http_client,
            "tools/call",
            {"name": "goobydesk_status", "arguments": {}},
            headers={"Authorization": authorization},
        )

    response = run_with_server(
        scenario, lambda request: pytest.fail("no request should be sent")
    )

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"].startswith("Bearer")
    assert API_KEY not in response.text


@pytest.mark.parametrize(
    ("headers", "expected_status"),
    [
        ({"Host": "localhost:5201"}, 200),
        ({"Host": "mcp.example.com"}, 200),
        ({"Host": "mcp.example.com:443"}, 200),
        ({"Host": "evil.example.com"}, 421),
        ({"Origin": "https://evil.example.com"}, 403),
    ],
)
def test_only_known_hosts_and_non_browser_requests_are_served(headers, expected_status):
    async def scenario(http_client):
        return await post(http_client, "tools/list", headers=headers)

    response = run_with_server(scenario, allowed_hosts=("mcp.example.com",))

    assert response.status_code == expected_status


def test_concurrent_users_never_mix_keys():
    async def handler(request):
        await asyncio.sleep(0.001)
        authorization = request.headers["Authorization"]
        return httpx.Response(200, json={"roles": [authorization]})

    api_keys = [API_KEY, OTHER_KEY] * 10

    async def scenario(http_client):
        return await asyncio.gather(
            *(
                post(
                    http_client,
                    "tools/call",
                    {"name": "goobydesk_status", "arguments": {}},
                    headers={"Authorization": f"Bearer {api_key}"},
                )
                for api_key in api_keys
            )
        )

    responses = run_with_server(scenario, handler)

    assert [
        read_result(response.json()["result"])["roles"] for response in responses
    ] == [[f"Bearer {api_key}"] for api_key in api_keys]


def test_keys_never_reach_logs(caplog):
    caplog.set_level(logging.DEBUG)

    call_tool("goobydesk_status")
    call_tool("list_tickets", handler=lambda request: httpx.Response(500))

    assert caplog.records
    assert API_KEY not in caplog.text
