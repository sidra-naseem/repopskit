from fastapi.testclient import TestClient


def test_index_renders_without_cdn(client: TestClient) -> None:
    r = client.get("/")
    assert r.status_code == 200
    assert "/ui/orders" in r.text
    assert "/static/htmx.min.js" in r.text
    assert "http://" not in r.text and "https://" not in r.text


def test_htmx_served_locally(client: TestClient) -> None:
    r = client.get("/static/htmx.min.js")
    assert r.status_code == 200 and "htmx" in r.text


def test_partial_empty(client: TestClient) -> None:
    assert "No orders yet" in client.get("/ui/orders").text


def test_partial_lists_orders(client: TestClient, make_order) -> None:  # type: ignore[no-untyped-def]
    make_order(sku="WIDGET")
    html = client.get("/ui/orders").text
    assert "WIDGET" in html and 'id="order-1"' in html and "750" in html


def test_dropdown_offers_only_valid_next_states(client: TestClient, make_order) -> None:  # type: ignore[no-untyped-def]
    make_order()
    html = client.get("/ui/orders").text
    assert 'value="paid"' in html and 'value="cancelled"' in html
    assert 'value="shipped"' not in html


def test_ui_status_change(client: TestClient, make_order) -> None:  # type: ignore[no-untyped-def]
    oid = make_order()["id"]
    r = client.post(f"/ui/orders/{oid}/status", data={"status": "paid"})
    assert r.status_code == 200 and 'value="paid" selected' in r.text
    assert client.get(f"/orders/{oid}").json()["status"] == "paid"


def test_ui_invalid_transition_shows_error(client: TestClient, make_order) -> None:  # type: ignore[no-untyped-def]
    oid = make_order()["id"]
    r = client.post(f"/ui/orders/{oid}/status", data={"status": "delivered"})
    assert (
        r.status_code == 409
        and "created -&gt; delivered" in r.text
        or "created -> delivered" in r.text
    )


def test_ui_unknown_order_and_status(client: TestClient, make_order) -> None:  # type: ignore[no-untyped-def]
    assert client.post("/ui/orders/99/status", data={"status": "paid"}).status_code == 404
    oid = make_order()["id"]
    assert client.post(f"/ui/orders/{oid}/status", data={"status": "lost"}).status_code == 422
