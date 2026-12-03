from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import service

PATHS = [
    ["paid", "shipped", "delivered"],
    ["paid", "cancelled"],
    ["cancelled"],
]


def patch(client: TestClient, oid: object, status: str):  # type: ignore[no-untyped-def]
    return client.patch(f"/orders/{oid}/status", json={"status": status})


def test_valid_paths(client: TestClient, make_order) -> None:  # type: ignore[no-untyped-def]
    for path in PATHS:
        oid = make_order()["id"]
        for step in path:
            r = patch(client, oid, step)
            assert r.status_code == 200 and r.json()["status"] == step


def test_invalid_transition_409(client: TestClient, make_order) -> None:  # type: ignore[no-untyped-def]
    oid = make_order()["id"]
    r = patch(client, oid, "shipped")
    assert r.status_code == 409
    assert "created -> shipped" in r.json()["detail"]
    assert client.get(f"/orders/{oid}").json()["status"] == "created"


def test_terminal_states_locked(client: TestClient, make_order) -> None:  # type: ignore[no-untyped-def]
    oid = make_order()["id"]
    patch(client, oid, "cancelled")
    assert patch(client, oid, "paid").status_code == 409
    assert patch(client, oid, "created").status_code == 409


def test_same_status_is_409(client: TestClient, make_order) -> None:  # type: ignore[no-untyped-def]
    oid = make_order()["id"]
    assert patch(client, oid, "created").status_code == 409


def test_unknown_order_404(client: TestClient) -> None:
    assert patch(client, 42, "paid").status_code == 404


def test_unknown_status_422(client: TestClient, make_order) -> None:  # type: ignore[no-untyped-def]
    oid = make_order()["id"]
    assert patch(client, oid, "lost").status_code == 422
    assert client.patch(f"/orders/{oid}/status", json={}).status_code == 422


def test_updated_at_changes(client: TestClient, make_order) -> None:  # type: ignore[no-untyped-def]
    made = make_order()
    r = patch(client, made["id"], "paid").json()
    assert r["updated_at"] > made["updated_at"]
    assert r["created_at"] == made["created_at"]


def test_history_rows_appended(client: TestClient, make_order, session: Session) -> None:  # type: ignore[no-untyped-def]
    oid = make_order()["id"]
    patch(client, oid, "paid")
    patch(client, oid, "shipped")
    patch(client, oid, "created")  # rejected: no row
    rows = [(h.from_status, h.to_status) for h in service.history(session, int(oid))]  # type: ignore[call-overload]
    assert rows == [(None, "created"), ("created", "paid"), ("paid", "shipped")]
