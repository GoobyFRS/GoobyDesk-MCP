"""Read-only access to GoobyDesk's JSON-backed records."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class GoobyDeskDataError(RuntimeError):
    """Raised when GoobyDesk data cannot be read or has an invalid shape."""


class GoobyDeskDataStore:
    """Read GoobyDesk records from its configured production data directory."""

    def __init__(self, data_directory: Path) -> None:
        self.data_directory = data_directory.expanduser().resolve()

    def status(self) -> dict[str, Any]:
        """Return connection and expected-file status without exposing records."""
        expected_files = {
            "tickets": "tickets.json",
            "changes": "changes.json",
        }
        files = {
            name: (self.data_directory / filename).is_file()
            for name, filename in expected_files.items()
        }
        return {
            "service": "GoobyDesk",
            "data_directory_configured": self.data_directory.is_dir(),
            "files": files,
        }

    def list_tickets(
        self,
        status: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Return tickets, optionally filtered by status."""
        records = self._read_list("tickets.json")
        if status:
            normalized_status = status.casefold()
            records = [
                record
                for record in records
                if str(record.get("ticket_status", "")).casefold()
                == normalized_status
            ]
        return records[: self._validate_limit(limit)]

    def get_ticket(self, ticket_number: str) -> dict[str, Any] | None:
        """Return one ticket by ticket number, or ``None`` when absent."""
        normalized_number = self._validate_identifier(ticket_number, "ticket number")
        return next(
            (
                record
                for record in self._read_list("tickets.json")
                if record.get("ticket_number") == normalized_number
            ),
            None,
        )

    def list_changes(
        self,
        status: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Return change requests, optionally filtered by status."""
        records = self._read_list("changes.json")
        if status:
            normalized_status = status.casefold()
            records = [
                record
                for record in records
                if str(record.get("change_status", "")).casefold()
                == normalized_status
            ]
        return records[: self._validate_limit(limit)]

    def get_change(self, change_number: str) -> dict[str, Any] | None:
        """Return one change request by change number, or ``None`` when absent."""
        normalized_number = self._validate_identifier(
            change_number,
            "change number",
        )
        return next(
            (
                record
                for record in self._read_list("changes.json")
                if record.get("change_number") == normalized_number
            ),
            None,
        )

    def _read_list(self, filename: str) -> list[dict[str, Any]]:
        path = self.data_directory / filename
        try:
            with path.open("r", encoding="utf-8") as data_file:
                payload = json.load(data_file)
        except FileNotFoundError as exc:
            raise GoobyDeskDataError(
                f"GoobyDesk data file is missing: {path}"
            ) from exc
        except json.JSONDecodeError as exc:
            raise GoobyDeskDataError(
                f"GoobyDesk data file is not valid JSON: {path}"
            ) from exc
        except OSError as exc:
            raise GoobyDeskDataError(
                f"GoobyDesk data file could not be read: {path}"
            ) from exc

        if not isinstance(payload, list) or not all(
            isinstance(record, dict) for record in payload
        ):
            raise GoobyDeskDataError(
                f"GoobyDesk data file must contain a list of objects: {path}"
            )
        return payload

    @staticmethod
    def _validate_limit(limit: int) -> int:
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise ValueError("limit must be an integer")
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        return limit

    @staticmethod
    def _validate_identifier(identifier: str, label: str) -> str:
        if not isinstance(identifier, str) or not identifier.strip():
            raise ValueError(f"{label} must be a non-empty string")
        return identifier.strip()
