from datetime import UTC, datetime

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Order, OrderStatusHistory

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def mk(**over: object) -> Order:
    base: dict[str, object] = {
        "customer_email": "a@example.com",
        "sku": "S",
        "quantity": 1,
        "unit_price_cents": 0,
        "total_cents": 0,
        "created_at": NOW,
        "updated_at": NOW,
    }
    return Order(**{**base, **over})


def test_default_status_created(session: Session) -> None:
    o = mk()
    session.add(o)
    session.commit()
    assert o.status == "created"


def test_check_constraints(session: Session) -> None:
    for bad in ({"quantity": 0}, {"unit_price_cents": -1}, {"status": "lost"}):
        session.add(mk(**bad))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()


def test_indexes_exist(session: Session) -> None:
    insp = inspect(session.get_bind())
    assert "ix_orders_status" in {i["name"] for i in insp.get_indexes("orders")}
    hist = insp.get_indexes("order_status_history")
    assert any(i["column_names"] == ["order_id"] for i in hist)


def test_history_requires_existing_order(session: Session) -> None:
    session.add(OrderStatusHistory(order_id=999, to_status="created", changed_at=NOW))
    with pytest.raises(IntegrityError):
        session.commit()


def test_utc_roundtrip_and_naive_rejected(session: Session) -> None:
    o = mk()
    session.add(o)
    session.commit()
    session.expire_all()
    got = session.scalars(select(Order)).one()
    assert got.created_at == NOW and got.created_at.utcoffset() is not None
    session.add(mk(created_at=datetime(2026, 1, 1)))
    with pytest.raises(Exception, match="naive"):
        session.commit()
    session.rollback()
