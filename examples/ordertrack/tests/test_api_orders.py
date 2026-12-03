from fastapi.testclient import TestClient

from tests.conftest import PAYLOAD


def test_health(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_create_order(client: TestClient) -> None:
    r = client.post("/orders", json=PAYLOAD)
    body = r.json()
    assert r.status_code == 201
    assert body["status"] == "created"
    assert body["total_cents"] == 750
    assert body["id"] == 1
    assert body["created_at"] == body["updated_at"]


def test_create_zero_price_total(client: TestClient) -> None:
    r = client.post("/orders", json={**PAYLOAD, "unit_price_cents": 0})
    assert r.status_code == 201 and r.json()["total_cents"] == 0


def test_create_validation_errors(client: TestClient) -> None:
    bad = [
        {"customer_email": "nope"},
        {"sku": ""},
        {"sku": "x" * 65},
        {"quantity": 0},
        {"quantity": 1001},
        {"unit_price_cents": -1},
        {"quantity": "many"},
    ]
    for over in bad:
        assert client.post("/orders", json={**PAYLOAD, **over}).status_code == 422, over


def test_create_missing_fields(client: TestClient) -> None:
    assert client.post("/orders", json={}).status_code == 422
    assert client.post("/orders", json={"sku": "x"}).status_code == 422


def test_get_order(client: TestClient, make_order) -> None:  # type: ignore[no-untyped-def]
    made = make_order()
    r = client.get(f"/orders/{made['id']}")
    assert r.status_code == 200 and r.json() == made


def test_get_unknown_order_404(client: TestClient) -> None:
    assert client.get("/orders/999").status_code == 404


def test_get_bad_id_422(client: TestClient) -> None:
    assert client.get("/orders/abc").status_code == 422


def test_list_default_and_ordering(client: TestClient, make_order) -> None:  # type: ignore[no-untyped-def]
    for i in range(3):
        make_order(sku=f"S{i}")
    ids = [o["id"] for o in client.get("/orders").json()]
    assert ids == [1, 2, 3]


def test_list_default_limit_is_20(client: TestClient, make_order) -> None:  # type: ignore[no-untyped-def]
    for _ in range(22):
        make_order()
    assert len(client.get("/orders").json()) == 20


def test_list_limit_offset(client: TestClient, make_order) -> None:  # type: ignore[no-untyped-def]
    for _ in range(5):
        make_order()
    ids = [o["id"] for o in client.get("/orders?limit=2&offset=2").json()]
    assert ids == [3, 4]


def test_list_limit_bounds(client: TestClient) -> None:
    assert client.get("/orders?limit=0").status_code == 422
    assert client.get("/orders?limit=101").status_code == 422
    assert client.get("/orders?limit=100").status_code == 200
    assert client.get("/orders?offset=-1").status_code == 422


def test_list_filter_by_status(client: TestClient, make_order) -> None:  # type: ignore[no-untyped-def]
    a = make_order()
    make_order()
    client.patch(f"/orders/{a['id']}/status", json={"status": "paid"})
    paid = client.get("/orders?status=paid").json()
    assert [o["id"] for o in paid] == [a["id"]]
    assert len(client.get("/orders?status=created").json()) == 1


def test_list_invalid_status_422(client: TestClient) -> None:
    assert client.get("/orders?status=lost").status_code == 422
