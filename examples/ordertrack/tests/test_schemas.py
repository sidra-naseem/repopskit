from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas import OrderCreate, StatusUpdate

VALID: dict[str, Any] = {
    "customer_email": "a@example.com",
    "sku": "ABC-1",
    "quantity": 2,
    "unit_price_cents": 150,
}


def make(**over: Any) -> OrderCreate:
    return OrderCreate(**{**VALID, **over})


def test_valid_order() -> None:
    o = make()
    assert o.quantity == 2


def test_bad_email() -> None:
    for email in ["nope", "a@", "@example.com", ""]:
        with pytest.raises(ValidationError):
            make(customer_email=email)


def test_bad_sku() -> None:
    for sku in ["", "x" * 65]:
        with pytest.raises(ValidationError):
            make(sku=sku)


def test_sku_bounds_ok() -> None:
    for sku in ["x", "x" * 64]:
        assert make(sku=sku).sku == sku


def test_bad_quantity() -> None:
    for qty in [0, -1, 1001]:
        with pytest.raises(ValidationError):
            make(quantity=qty)


def test_quantity_bounds_ok() -> None:
    for qty in [1, 1000]:
        assert make(quantity=qty).quantity == qty


def test_negative_price_rejected() -> None:
    with pytest.raises(ValidationError):
        make(unit_price_cents=-1)


def test_zero_price_ok() -> None:
    assert make(unit_price_cents=0).unit_price_cents == 0


def test_non_integer_quantity_rejected() -> None:
    with pytest.raises(ValidationError):
        make(quantity="two")


def test_status_update_unknown_status() -> None:
    with pytest.raises(ValidationError):
        StatusUpdate(status="lost")  # type: ignore[arg-type]


def test_status_update_valid() -> None:
    assert StatusUpdate(status="paid").status.value == "paid"
