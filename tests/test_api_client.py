"""Tests for the GoobyDesk HTTP client, using mocked responses only."""

import asyncio
import json
import logging
import traceback

import httpx
import pytest

from goobydesk_mcp.api_client import (
    GoobyDeskApiClient,
    GoobyDeskApiError,
    GoobyDeskConfigError,
    is_valid_api_key,
    load_base_url,
)

BASE_URL = "https://desk.example.com"
API_KEY = f"gdk_{'a' * 12}_{'B' * 43}"
OTHER_KEY = f"gdk_{'c' * 12}_{'D' * 43}"


def make_client(handler):
    return GoobyDeskApiClient(BASE_URL, transport=httpx.MockTransport(handler))


def respond_with(*args, **kwargs):
    return make_client(lambda request: httpx.Response(*args, **kwargs))


def ticket_page(offset=0, **overrides):
    payload = {
        "tickets": [{"ticket_number": "TKT-2026-0001"}],
        "count": 1,
        "total": 7,
        "limit": 1,
        "offset": offset,
    }
    return payload | overrides


def test_lists_tickets_with_filter_paging_and_bearer_key():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=ticket_page(offset=3))

    page = asyncio.run(
        make_client(handler).list_tickets(API_KEY, status=" Open ", limit=1, offset=3)
    )

    assert page.records == [{"ticket_number": "TKT-2026-0001"}]
    assert (page.total, page.limit, page.offset) == (7, 1, 3)
    assert len(requests) == 1
    assert requests[0].method == "GET"
    assert requests[0].url.path == "/mcp-api/v1/tickets"
    assert dict(requests[0].url.params) == {
        "limit": "1",
        "offset": "3",
        "status": "Open",
    }
    assert requests[0].headers["Authorization"] == f"Bearer {API_KEY}"


@pytest.mark.parametrize(
    ("method_name", "arguments", "path", "payload", "expected"),
    [
        ("get_identity", (), "/me", {"roles": ["admin"]}, {"roles": ["admin"]}),
        ("get_ticket", ("TKT-1",), "/tickets/TKT-1", {"ticket": {"a": 1}}, {"a": 1}),
        ("get_change", ("CHG-1",), "/changes/CHG-1", {"change": {"b": 2}}, {"b": 2}),
    ],
)
def test_reads_single_objects(method_name, arguments, path, payload, expected):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=payload)

    method = getattr(make_client(handler), method_name)

    assert asyncio.run(method(API_KEY, *arguments)) == expected
    assert [(request.method, request.url.path) for request in requests] == [
        ("GET", f"/mcp-api/v1{path}")
    ]


def test_lists_changes():
    client = respond_with(
        200, json={"changes": [{"change_number": "CHG-1"}], "total": 1, "offset": 0}
    )

    page = asyncio.run(client.list_changes(API_KEY))

    assert page.records == [{"change_number": "CHG-1"}]


@pytest.mark.parametrize(
    ("status_code", "message"),
    [
        (302, "HTTP 302"),
        (400, "request parameters"),
        (401, "rejected the API key"),
        (403, "lacks the role"),
        (500, "HTTP 500"),
        (503, "HTTP 503"),
    ],
)
def test_http_failures_are_safe_and_not_retried(status_code, message):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(
            status_code,
            headers={"Location": "https://elsewhere.example.com/"},
            text=f"upstream detail {API_KEY}",
        )

    with pytest.raises(GoobyDeskApiError, match=message) as raised:
        asyncio.run(make_client(handler).list_tickets(API_KEY))

    assert "upstream detail" not in str(raised.value)
    assert len(requests) == 1


def test_missing_record_differs_from_missing_api():
    missing_record = respond_with(404, json={"error": "Ticket not found"})
    missing_api = respond_with(404, text="<html>Not found</html>")

    with pytest.raises(GoobyDeskApiError, match="no record"):
        asyncio.run(missing_record.get_ticket(API_KEY, "TKT-1"))
    with pytest.raises(GoobyDeskApiError, match="Check the base URL"):
        asyncio.run(missing_api.get_ticket(API_KEY, "TKT-1"))


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (httpx.ReadTimeout("slow"), "in time"),
        (httpx.ConnectTimeout("slow"), "in time"),
        (httpx.ConnectError("refused"), "could not be reached"),
    ],
)
def test_connection_failures(error, message):
    def handler(request):
        raise error

    with pytest.raises(GoobyDeskApiError, match=message):
        asyncio.run(make_client(handler).get_identity(API_KEY))


@pytest.mark.parametrize(
    "response_arguments",
    [
        {"text": "<html>login</html>"},
        {"json": []},
        {"json": {}},
        {"json": ticket_page(tickets="wrong")},
        {"json": ticket_page(tickets=["wrong"])},
        {"json": ticket_page(total=None)},
    ],
)
def test_malformed_success_responses_are_rejected(response_arguments):
    with pytest.raises(GoobyDeskApiError, match="unexpected format"):
        asyncio.run(respond_with(200, **response_arguments).list_tickets(API_KEY))


def test_goobydesk_without_paging_is_reported():
    payload = ticket_page()
    del payload["offset"]

    with pytest.raises(GoobyDeskApiError, match="Upgrade GoobyDesk"):
        asyncio.run(respond_with(200, json=payload).list_tickets(API_KEY))


@pytest.mark.parametrize(
    "arguments",
    [
        {"limit": 0},
        {"limit": 101},
        {"limit": True},
        {"limit": "5"},
        {"offset": -1},
        {"offset": 1.5},
        {"status": " "},
        {"status": "x" * 65},
        {"status": "open\nclosed"},
    ],
)
def test_invalid_list_arguments_send_no_request(arguments):
    def handler(request):
        pytest.fail("no request should be sent")

    with pytest.raises(ValueError):
        asyncio.run(make_client(handler).list_tickets(API_KEY, **arguments))


@pytest.mark.parametrize("identifier", ["", "..", "../me", "a/b", "a?b", "x" * 129])
def test_unsafe_identifiers_send_no_request(identifier):
    def handler(request):
        pytest.fail("no request should be sent")

    with pytest.raises(ValueError, match="ticket number"):
        asyncio.run(make_client(handler).get_ticket(API_KEY, identifier))


@pytest.mark.parametrize(
    ("status_code", "message"),
    [
        (400, "No ticket was created"),
        (401, "rejected the API key"),
        (403, "lacks the role"),
        (404, "Check the base URL"),
        (405, "Upgrade GoobyDesk"),
        (422, "HR profile"),
        (200, "may have been created"),
        (201, "may have been created"),
        (302, "may have been created"),
        (500, "may have been created"),
        (502, "may have been created"),
    ],
)
def test_create_failures_are_safe_and_not_retried(status_code, message):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(
            status_code,
            headers={"Location": "https://elsewhere.example.com/"},
            text=f"upstream detail {API_KEY}",
        )

    with pytest.raises(GoobyDeskApiError, match=message) as raised:
        asyncio.run(make_client(handler).create_ticket(API_KEY, {}))

    assert "upstream detail" not in str(raised.value)
    assert API_KEY not in str(raised.value)
    assert len(requests) == 1


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (httpx.ConnectError("refused"), "No ticket was created"),
        (httpx.ConnectTimeout("slow"), "No ticket was created"),
        (httpx.ReadTimeout("slow"), "may have been created"),
        (httpx.RemoteProtocolError("closed"), "may have been created"),
    ],
)
def test_create_connection_failures_say_whether_a_ticket_may_exist(error, message):
    requests = []

    def handler(request):
        requests.append(request)
        raise error

    with pytest.raises(GoobyDeskApiError, match=message):
        asyncio.run(make_client(handler).create_ticket(API_KEY, {}))

    assert len(requests) == 1


@pytest.mark.parametrize("api_key", ["", None, "secret", f"{API_KEY}\n", f"{API_KEY}é"])
def test_malformed_keys_are_refused_without_being_echoed(api_key):
    def handler(request):
        pytest.fail("no request should be sent")

    assert not is_valid_api_key(api_key)
    with pytest.raises(ValueError) as raised:
        asyncio.run(make_client(handler).get_identity(api_key))
    assert str(raised.value) == "A valid GoobyDesk API key is required"


def test_concurrent_users_do_not_share_keys_or_cookies():
    seen_cookies = []

    async def handler(request):
        seen_cookies.append(request.headers.get("Cookie"))
        await asyncio.sleep(0)
        return httpx.Response(
            200,
            headers={"Set-Cookie": "session=private"},
            json={"roles": [], "echo": request.headers["Authorization"]},
        )

    async def run_requests():
        client = make_client(handler)
        api_keys = [API_KEY, OTHER_KEY] * 10
        identities = await asyncio.gather(
            *(client.get_identity(api_key) for api_key in api_keys)
        )
        return api_keys, identities

    api_keys, identities = asyncio.run(run_requests())

    assert [identity["echo"] for identity in identities] == [
        f"Bearer {api_key}" for api_key in api_keys
    ]
    assert set(seen_cookies) == {None}


def test_key_is_absent_from_logs_errors_and_client_state(caplog):
    caplog.set_level(logging.DEBUG)

    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    client = make_client(handler)
    with pytest.raises(GoobyDeskApiError) as raised:
        asyncio.run(client.get_identity(API_KEY))
    asyncio.run(respond_with(200, json={"roles": []}).get_identity(API_KEY))

    assert API_KEY not in caplog.text
    assert API_KEY not in "".join(traceback.format_exception(raised.value))
    assert API_KEY not in repr(vars(client))


@pytest.mark.parametrize(
    ("raw_url", "expected"),
    [
        ("https://desk.example.com/", "https://desk.example.com"),
        (" https://example.com/desk/ ", "https://example.com/desk"),
        ("http://localhost:5200", "http://localhost:5200"),
        ("http://127.0.0.1:8000", "http://127.0.0.1:8000"),
        ("http://[::1]:8000", "http://[::1]:8000"),
    ],
)
def test_accepts_safe_base_urls(raw_url, expected):
    assert load_base_url({"GOOBYDESK_API_BASE_URL": raw_url}) == expected


@pytest.mark.parametrize(
    ("raw_url", "message"),
    [
        ("", "not set"),
        ("   ", "not set"),
        ("desk.example.com", "full http"),
        ("ftp://desk.example.com", "full http"),
        ("https://", "full http"),
        ("https://desk.example.com:port", "not a valid URL"),
        ("http://desk.example.com", "must use https"),
        ("http://localhost.example.com", "must use https"),
        ("https://user:hunter2@desk.example.com", "credentials"),
        ("https://desk.example.com/?a=1", "query"),
    ],
)
def test_rejects_missing_or_unsafe_base_urls(raw_url, message):
    with pytest.raises(GoobyDeskConfigError, match=message) as raised:
        load_base_url({"GOOBYDESK_API_BASE_URL": raw_url})
    assert "hunter2" not in str(raised.value)


def test_missing_base_url_setting_is_reported():
    with pytest.raises(GoobyDeskConfigError, match="not set"):
        load_base_url({})


ASSIGNED = {"ticket_number": "TKT-1", "assigned_to": "alice"}


@pytest.mark.parametrize(
    ("technician", "assignee"),
    [(None, None), ("bob_2", "bob_2"), (" Bob-2 ", "Bob-2")],
)
def test_assign_sends_one_post_with_the_assignee(technician, assignee):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={"ticket": ASSIGNED})

    client = make_client(handler)
    ticket = asyncio.run(client.assign_ticket(API_KEY, "TKT-1", technician))

    assert ticket == ASSIGNED
    assert [(request.method, request.url.path) for request in requests] == [
        ("POST", "/mcp-api/v1/tickets/TKT-1/assign")
    ]
    assert json.loads(requests[0].content) == {"assignee": assignee}
    assert requests[0].headers["Authorization"] == f"Bearer {API_KEY}"


@pytest.mark.parametrize(
    "technician",
    ["", "   ", "ab", "x" * 33, "bob smith", "bob@example.com", "bob\nx", 5, False],
)
def test_invalid_technicians_send_no_request_and_are_not_echoed(technician):
    def handler(request):
        pytest.fail("no request should be sent")

    with pytest.raises(ValueError) as raised:
        asyncio.run(make_client(handler).assign_ticket(API_KEY, "TKT-1", technician))

    assert str(raised.value) == (
        "technician must be a username of 3-32 letters, digits, hyphens, "
        "or underscores"
    )


@pytest.mark.parametrize("identifier", ["", "..", "../me", "a/b", "a?b", "TKT-1\n"])
def test_assign_refuses_unsafe_ticket_numbers(identifier):
    def handler(request):
        pytest.fail("no request should be sent")

    with pytest.raises(ValueError, match="ticket number"):
        asyncio.run(make_client(handler).assign_ticket(API_KEY, identifier))


@pytest.mark.parametrize(
    ("status_code", "message"),
    [
        (400, "rejected the assignment"),
        (401, "rejected the API key"),
        (403, "lacks the role"),
        (404, "Check the base URL"),
        (405, "Upgrade GoobyDesk"),
        (422, "not a GoobyDesk technician"),
        (200, "did not confirm"),
        (201, "did not confirm"),
        (302, "did not confirm"),
        (500, "did not confirm"),
    ],
)
def test_assign_failures_are_safe_and_not_retried(status_code, message):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(
            status_code,
            headers={"Location": "https://elsewhere.example.com/"},
            text=f"upstream detail {API_KEY}",
        )

    with pytest.raises(GoobyDeskApiError, match=message) as raised:
        asyncio.run(make_client(handler).assign_ticket(API_KEY, "TKT-1", "bob"))

    assert "upstream detail" not in str(raised.value)
    assert API_KEY not in str(raised.value)
    assert "bob" not in str(raised.value)
    assert len(requests) == 1


def test_assign_reports_a_missing_ticket():
    client = respond_with(404, json={"error": "Ticket not found"})

    with pytest.raises(GoobyDeskApiError, match="no record"):
        asyncio.run(client.assign_ticket(API_KEY, "TKT-1"))


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {},
        {"ticket": "TKT-1"},
        {"ticket": {"assigned_to": "alice"}},
        {"ticket": ASSIGNED | {"ticket_number": "TKT-2"}},
        {"ticket": {"ticket_number": "TKT-1"}},
        {"ticket": ASSIGNED | {"assigned_to": ""}},
        {"ticket": ASSIGNED | {"assigned_to": None}},
    ],
)
def test_unconfirmed_assignments_are_reported_as_unknown(payload):
    with pytest.raises(GoobyDeskApiError, match="did not confirm"):
        asyncio.run(respond_with(200, json=payload).assign_ticket(API_KEY, "TKT-1"))


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (httpx.ConnectError("refused"), "was not assigned"),
        (httpx.ConnectTimeout("slow"), "was not assigned"),
        (httpx.ReadTimeout("slow"), "may have been made"),
        (httpx.RemoteProtocolError("closed"), "may have been made"),
    ],
)
def test_assign_connection_failures_say_whether_it_may_have_happened(error, message):
    requests = []

    def handler(request):
        requests.append(request)
        raise error

    with pytest.raises(GoobyDeskApiError, match=message):
        asyncio.run(make_client(handler).assign_ticket(API_KEY, "TKT-1"))

    assert len(requests) == 1
