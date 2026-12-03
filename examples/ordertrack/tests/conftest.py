from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import create_app


class FixedClock:
    """Deterministic clock; each call advances one second."""

    def __init__(self) -> None:
        self.now = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        current = self.now
        self.now += timedelta(seconds=1)
        return current


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock()


@pytest.fixture
def client(clock: FixedClock) -> Iterator[TestClient]:
    app = create_app("sqlite://", clock=clock)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def session(client: TestClient) -> Iterator[Session]:
    with client.app.state.sessionmaker() as s:  # type: ignore[attr-defined]
        yield s


PAYLOAD = {
    "customer_email": "a@example.com",
    "sku": "ABC-1",
    "quantity": 3,
    "unit_price_cents": 250,
}


@pytest.fixture
def make_order(client: TestClient):  # type: ignore[no-untyped-def]
    def _make(**over: object) -> dict[str, object]:
        r = client.post("/orders", json={**PAYLOAD, **over})
        assert r.status_code == 201, r.text
        data: dict[str, object] = r.json()
        return data

    return _make
