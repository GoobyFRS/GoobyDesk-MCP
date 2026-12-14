import json

import pytest

from goobydesk_mcp.data_store import GoobyDeskDataError, GoobyDeskDataStore


@pytest.fixture
def data_store(tmp_path):
    (tmp_path / "tickets.json").write_text(
        json.dumps(
            [
                {"ticket_number": "TKT-1", "ticket_status": "Open"},
                {"ticket_number": "TKT-2", "ticket_status": "Closed"},
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "changes.json").write_text(
        json.dumps(
            [
                {"change_number": "CHG-1", "change_status": "pending"},
                {"change_number": "CHG-2", "change_status": "approved"},
            ]
        ),
        encoding="utf-8",
    )
    return GoobyDeskDataStore(tmp_path)


def test_lists_and_filters_tickets(data_store):
    assert data_store.list_tickets(status="open") == [
        {"ticket_number": "TKT-1", "ticket_status": "Open"}
    ]


def test_gets_change_by_number(data_store):
    assert data_store.get_change("CHG-2") == {
        "change_number": "CHG-2",
        "change_status": "approved",
    }


def test_rejects_invalid_limit(data_store):
    with pytest.raises(ValueError, match="between 1 and 100"):
        data_store.list_tickets(limit=101)


def test_rejects_invalid_data_shape(tmp_path):
    (tmp_path / "tickets.json").write_text("{}", encoding="utf-8")
    store = GoobyDeskDataStore(tmp_path)

    with pytest.raises(GoobyDeskDataError, match="list of objects"):
        store.list_tickets()
