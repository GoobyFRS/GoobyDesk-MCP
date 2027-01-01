"""HTTP client for GoobyDesk's ``/mcp-api/v1`` endpoints."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import httpx

API_BASE_URL_VARIABLE = "GOOBYDESK_API_BASE_URL"
API_PREFIX = "/mcp-api/v1"
DEFAULT_LIMIT = 50
MAX_LIMIT = 100
MAX_STATUS_LENGTH = 64
REQUEST_TIMEOUT = httpx.Timeout(15.0, connect=5.0)
# GoobyDesk sends email and notifications before it answers writes.
CREATE_TIMEOUT = httpx.Timeout(60.0, connect=5.0)

_API_KEY_PATTERN = re.compile(r"gdk_[0-9a-f]{12}_[A-Za-z0-9_-]{43}")
_IDENTIFIER_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")
_USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_-]{3,32}")
_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
_STATUS_MESSAGES = {
    400: "GoobyDesk rejected the request parameters.",
    401: "GoobyDesk rejected the API key. It may be invalid, expired, or revoked, "
    "or the account may be locked.",
    403: "This GoobyDesk account lacks the role required for tickets and changes.",
}
_CREATE_STATUS_MESSAGES = _STATUS_MESSAGES | {
    400: "GoobyDesk rejected the ticket details. No ticket was created.",
    404: "GoobyDesk's MCP API was not found. Check the base URL and GoobyDesk version.",
    405: "This GoobyDesk version cannot create tickets through its API. "
    "Upgrade GoobyDesk.",
    422: "Your GoobyDesk HR profile needs a name. Add one, or give a requestor name. "
    "No ticket was created.",
}
_UNKNOWN_OUTCOME_MESSAGE = (
    "GoobyDesk did not confirm the ticket, but it may have been created. Check "
    "recent tickets before trying again."
)
_ASSIGN_STATUS_MESSAGES = _STATUS_MESSAGES | {
    400: "GoobyDesk rejected the assignment request. The ticket was not assigned.",
    405: "This GoobyDesk version cannot assign tickets through its API. "
    "Upgrade GoobyDesk.",
    422: "The assignee is not a GoobyDesk technician. The ticket was not assigned.",
}
_UNKNOWN_ASSIGNMENT_MESSAGE = (
    "GoobyDesk did not confirm the assignment, but it may have been made. Check "
    "the ticket before trying again."
)


class GoobyDeskConfigError(RuntimeError):
    """Raised when the GoobyDesk connection settings are missing or unsafe."""


class GoobyDeskApiError(RuntimeError):
    """Raised when a GoobyDesk request fails; the message is safe to show users."""


@dataclass(frozen=True)
class RecordPage:
    """One page of records, newest first.

    Attributes:
        records: Records on this page.
        total: Number of matching records across all pages.
        limit: Maximum records requested for this page.
        offset: Number of newer matching records skipped.
    """

    records: list[dict[str, Any]]
    total: int
    limit: int
    offset: int


def load_base_url(environment: Mapping[str, str] | None = None) -> str:
    """Return the validated GoobyDesk base URL from the environment.

    Args:
        environment: Settings to read. Defaults to ``os.environ``.

    Returns:
        The base URL without a trailing slash.

    Raises:
        GoobyDeskConfigError: The URL is missing, malformed, or would send API
            keys over plain HTTP to another machine.
    """
    settings = os.environ if environment is None else environment
    raw_url = settings.get(API_BASE_URL_VARIABLE, "").strip()
    if not raw_url:
        raise GoobyDeskConfigError(f"{API_BASE_URL_VARIABLE} is not set.")
    return _validate_base_url(raw_url)


def is_valid_api_key(api_key: object) -> bool:
    """Return whether a value has the shape of a GoobyDesk API key."""
    return (
        isinstance(api_key, str) and _API_KEY_PATTERN.fullmatch(api_key) is not None
    )


class GoobyDeskApiClient:
    """Send requests to GoobyDesk using the calling user's API key.

    Keys are passed to each call and never stored. Every request uses its own
    connection and cookie jar, so nothing is shared between users.
    """

    def __init__(
        self,
        base_url: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """Create a client.

        Args:
            base_url: GoobyDesk's address, without the API path.
            transport: Optional replacement HTTP transport, used by tests.

        Raises:
            GoobyDeskConfigError: The base URL is malformed or unsafe.
        """
        self._base_url = _validate_base_url(base_url)
        self._transport = transport

    async def get_identity(self, api_key: str) -> dict[str, Any]:
        """Return the live identity and roles behind an API key.

        Raises:
            ValueError: The API key is malformed.
            GoobyDeskApiError: GoobyDesk refused or failed the request.
        """
        payload = await self._get("/me", api_key)
        if not isinstance(payload.get("roles"), list):
            raise _unexpected_response()
        return payload

    async def list_tickets(
        self,
        api_key: str,
        status: str | None = None,
        limit: int = DEFAULT_LIMIT,
        offset: int = 0,
    ) -> RecordPage:
        """Return a page of tickets, newest first.

        Args:
            api_key: The calling user's GoobyDesk API key.
            status: Optional ticket status to match, ignoring case.
            limit: Maximum records to return, from 1 to 100.
            offset: Number of newer matching records to skip.

        Raises:
            ValueError: An argument is invalid.
            GoobyDeskApiError: GoobyDesk refused or failed the request.
        """
        return await self._list_records("tickets", api_key, status, limit, offset)

    async def get_ticket(self, api_key: str, ticket_number: str) -> dict[str, Any]:
        """Return one ticket by its ticket number.

        Raises:
            ValueError: An argument is invalid.
            GoobyDeskApiError: The ticket is missing, or the request failed.
        """
        return await self._get_record("tickets", "ticket", api_key, ticket_number)

    async def create_ticket(
        self,
        api_key: str,
        ticket_fields: Mapping[str, str],
    ) -> dict[str, Any]:
        """Create one ticket and return the saved record.

        The request is never retried, because a repeat could create a duplicate.

        Args:
            api_key: The calling user's GoobyDesk API key.
            ticket_fields: Ticket fields, which GoobyDesk validates.

        Raises:
            ValueError: The API key is malformed.
            GoobyDeskApiError: GoobyDesk refused the ticket or did not confirm it.
        """
        try:
            response = await self._send(
                "POST",
                "/tickets",
                api_key,
                timeout=CREATE_TIMEOUT,
                json=dict(ticket_fields),
            )
        except (httpx.ConnectError, httpx.ConnectTimeout) as error:
            raise GoobyDeskApiError(
                "GoobyDesk could not be reached. No ticket was created."
            ) from error
        except httpx.HTTPError as error:
            raise GoobyDeskApiError(_UNKNOWN_OUTCOME_MESSAGE) from error

        if response.status_code in _CREATE_STATUS_MESSAGES:
            raise GoobyDeskApiError(_CREATE_STATUS_MESSAGES[response.status_code])
        payload = _decode_object(response) if response.status_code == 201 else None
        ticket = payload.get("ticket") if payload is not None else None
        if not isinstance(ticket, dict) or not ticket.get("ticket_number"):
            raise GoobyDeskApiError(_UNKNOWN_OUTCOME_MESSAGE)
        return ticket

    async def assign_ticket(
        self,
        api_key: str,
        ticket_number: str,
        technician: str | None = None,
    ) -> dict[str, Any]:
        """Assign one ticket to a technician and return the saved record.

        The request is never retried.

        Args:
            api_key: The calling user's GoobyDesk API key.
            ticket_number: Number of the ticket to assign.
            technician: Technician's username. ``None`` means the key's owner.

        Returns:
            The ticket as GoobyDesk saved it.

        Raises:
            ValueError: An argument is invalid.
            GoobyDeskApiError: GoobyDesk refused or did not confirm the assignment.
        """
        _validate_identifier(ticket_number, "ticket")
        assignee = None if technician is None else _validate_username(technician)
        try:
            response = await self._send(
                "POST",
                f"/tickets/{ticket_number}/assign",
                api_key,
                timeout=CREATE_TIMEOUT,
                json={"assignee": assignee},
            )
        except (httpx.ConnectError, httpx.ConnectTimeout) as error:
            raise GoobyDeskApiError(
                "GoobyDesk could not be reached. The ticket was not assigned."
            ) from error
        except httpx.HTTPError as error:
            raise GoobyDeskApiError(_UNKNOWN_ASSIGNMENT_MESSAGE) from error
        return _parse_assignment(response, ticket_number)

    async def list_changes(
        self,
        api_key: str,
        status: str | None = None,
        limit: int = DEFAULT_LIMIT,
        offset: int = 0,
    ) -> RecordPage:
        """Return a page of change requests, newest first.

        Args:
            api_key: The calling user's GoobyDesk API key.
            status: Optional change status to match, ignoring case.
            limit: Maximum records to return, from 1 to 100.
            offset: Number of newer matching records to skip.

        Raises:
            ValueError: An argument is invalid.
            GoobyDeskApiError: GoobyDesk refused or failed the request.
        """
        return await self._list_records("changes", api_key, status, limit, offset)

    async def get_change(self, api_key: str, change_number: str) -> dict[str, Any]:
        """Return one change request by its change number.

        Raises:
            ValueError: An argument is invalid.
            GoobyDeskApiError: The change is missing, or the request failed.
        """
        return await self._get_record("changes", "change", api_key, change_number)

    async def _list_records(
        self,
        collection: str,
        api_key: str,
        status: str | None,
        limit: int,
        offset: int,
    ) -> RecordPage:
        parameters: dict[str, str | int] = {
            "limit": _validate_integer(limit, "limit", 1, MAX_LIMIT),
            "offset": _validate_integer(offset, "offset", 0),
        }
        if status is not None:
            parameters["status"] = _validate_status(status)

        payload = await self._get(f"/{collection}", api_key, parameters)
        records = payload.get(collection)
        total = payload.get("total")
        if (
            not isinstance(records, list)
            or not all(isinstance(record, dict) for record in records)
            or not isinstance(total, int)
        ):
            raise _unexpected_response()
        # Older GoobyDesk versions ignore offset and would repeat the same page.
        if payload.get("offset") != offset:
            raise GoobyDeskApiError(
                "This GoobyDesk version does not support paging. "
                "Upgrade GoobyDesk to v1.1.37 or newer."
            )
        return RecordPage(records=records, total=total, limit=limit, offset=offset)

    async def _get_record(
        self,
        collection: str,
        record_name: str,
        api_key: str,
        identifier: str,
    ) -> dict[str, Any]:
        _validate_identifier(identifier, record_name)
        payload = await self._get(f"/{collection}/{identifier}", api_key)
        record = payload.get(record_name)
        if not isinstance(record, dict):
            raise _unexpected_response()
        return record

    async def _get(
        self,
        path: str,
        api_key: str,
        parameters: dict[str, str | int] | None = None,
    ) -> dict[str, Any]:
        try:
            response = await self._send("GET", path, api_key, params=parameters)
        except httpx.TimeoutException as error:
            raise GoobyDeskApiError("GoobyDesk did not respond in time.") from error
        except httpx.HTTPError as error:
            raise GoobyDeskApiError("GoobyDesk could not be reached.") from error
        return _parse_response(response)

    async def _send(
        self,
        method: str,
        path: str,
        api_key: str,
        timeout: httpx.Timeout = REQUEST_TIMEOUT,
        **request_options: Any,
    ) -> httpx.Response:
        # Checked here because httpx includes a malformed header in its errors.
        if not is_valid_api_key(api_key):
            raise ValueError("A valid GoobyDesk API key is required")

        async with httpx.AsyncClient(
            transport=self._transport,
            timeout=timeout,
            follow_redirects=False,
            # Never route plain-HTTP localhost traffic through a proxy.
            trust_env=self._base_url.startswith("https://"),
        ) as http_client:
            return await http_client.request(
                method,
                f"{self._base_url}{API_PREFIX}{path}",
                headers={
                    "Accept": "application/json",
                    "Authorization": f"Bearer {api_key}",
                },
                **request_options,
            )


def _validate_base_url(raw_url: str) -> str:
    # Messages omit the URL because it could contain credentials.
    try:
        parsed_url = httpx.URL(raw_url)
    except httpx.InvalidURL:
        raise GoobyDeskConfigError(
            f"{API_BASE_URL_VARIABLE} is not a valid URL."
        ) from None
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.host:
        raise GoobyDeskConfigError(
            f"{API_BASE_URL_VARIABLE} must be a full http:// or https:// URL."
        )
    if parsed_url.userinfo or parsed_url.query or parsed_url.fragment:
        raise GoobyDeskConfigError(
            f"{API_BASE_URL_VARIABLE} must not contain credentials, a query, "
            "or a fragment."
        )
    if parsed_url.scheme == "http" and parsed_url.host not in _LOCAL_HOSTS:
        raise GoobyDeskConfigError(
            f"{API_BASE_URL_VARIABLE} must use https:// unless GoobyDesk runs on "
            "localhost."
        )
    return str(parsed_url).rstrip("/")


def _validate_identifier(identifier: str, record_name: str) -> None:
    if (
        not isinstance(identifier, str)
        or _IDENTIFIER_PATTERN.fullmatch(identifier) is None
    ):
        raise ValueError(
            f"{record_name} number must be 1-128 letters, digits, hyphens, "
            "or underscores"
        )


def _validate_username(username: str) -> str:
    # The message omits the value, so usernames are never echoed.
    normalized_username = username.strip() if isinstance(username, str) else ""
    if _USERNAME_PATTERN.fullmatch(normalized_username) is None:
        raise ValueError(
            "technician must be a username of 3-32 letters, digits, hyphens, "
            "or underscores"
        )
    return normalized_username


def _validate_integer(
    value: int,
    label: str,
    minimum: int,
    maximum: int | None = None,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be an integer")
    if maximum is not None and not minimum <= value <= maximum:
        raise ValueError(f"{label} must be between {minimum} and {maximum}")
    if value < minimum:
        raise ValueError(f"{label} must be {minimum} or greater")
    return value


def _validate_status(status: str) -> str:
    normalized_status = status.strip() if isinstance(status, str) else ""
    if (
        not 1 <= len(normalized_status) <= MAX_STATUS_LENGTH
        or not normalized_status.isprintable()
    ):
        raise ValueError(
            f"status must be 1-{MAX_STATUS_LENGTH} printable characters"
        )
    return normalized_status


def _parse_response(response: httpx.Response) -> dict[str, Any]:
    """Return a successful JSON object, or raise an error without upstream text."""
    if response.status_code == 404:
        raise GoobyDeskApiError(_describe_not_found(response))
    if response.status_code != 200:
        raise GoobyDeskApiError(
            _STATUS_MESSAGES.get(
                response.status_code,
                f"GoobyDesk returned an unexpected HTTP {response.status_code} "
                "response.",
            )
        )
    payload = _decode_object(response)
    if payload is None:
        raise _unexpected_response()
    return payload


def _parse_assignment(
    response: httpx.Response,
    ticket_number: str,
) -> dict[str, Any]:
    """Return the assigned ticket, or raise an error without upstream text."""
    if response.status_code == 404:
        raise GoobyDeskApiError(_describe_not_found(response))
    if response.status_code in _ASSIGN_STATUS_MESSAGES:
        raise GoobyDeskApiError(_ASSIGN_STATUS_MESSAGES[response.status_code])
    payload = _decode_object(response) if response.status_code == 200 else None
    ticket = payload.get("ticket") if payload is not None else None
    if (
        not isinstance(ticket, dict)
        or ticket.get("ticket_number") != ticket_number
        or not ticket.get("assigned_to")
    ):
        raise GoobyDeskApiError(_UNKNOWN_ASSIGNMENT_MESSAGE)
    return ticket


def _describe_not_found(response: httpx.Response) -> str:
    # The API answers a missing record with JSON; a missing route returns HTML.
    if _decode_object(response) is not None:
        return "GoobyDesk has no record with that number."
    return (
        "GoobyDesk's MCP API was not found. Check the base URL and GoobyDesk version."
    )


def _decode_object(response: httpx.Response) -> dict[str, Any] | None:
    try:
        payload = response.json()
    except ValueError:
        return None
    return payload if isinstance(payload, dict) else None


def _unexpected_response() -> GoobyDeskApiError:
    return GoobyDeskApiError("GoobyDesk returned a response in an unexpected format.")
