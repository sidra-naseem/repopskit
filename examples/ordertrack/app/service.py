"""Order operations. The clock is injected so tests stay deterministic."""

from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Order, OrderStatusHistory
from app.schemas import OrderCreate, Status
from app.state_machine import check_transition

Clock = Callable[[], datetime]


def system_clock() -> datetime:
    return datetime.now(UTC)


class OrderNotFound(Exception):  # noqa: N818
    pass


def create_order(session: Session, data: OrderCreate, now: datetime) -> Order:
    order = Order(
        customer_email=str(data.customer_email),
        sku=data.sku,
        quantity=data.quantity,
        unit_price_cents=data.unit_price_cents,
        total_cents=data.quantity * data.unit_price_cents,
        status=Status.created.value,
        created_at=now,
        updated_at=now,
    )
    session.add(order)
    session.flush()
    session.add(
        OrderStatusHistory(
            order_id=order.id, from_status=None, to_status=Status.created.value, changed_at=now
        )
    )
    session.commit()
    return order


def get_order(session: Session, order_id: int) -> Order:
    order = session.get(Order, order_id)
    if order is None:
        raise OrderNotFound(order_id)
    return order


def list_orders(
    session: Session, status: Status | None = None, limit: int = 20, offset: int = 0
) -> list[Order]:
    stmt = select(Order).order_by(Order.id.asc()).limit(limit).offset(offset)
    if status is not None:
        stmt = stmt.where(Order.status == status.value)
    return list(session.scalars(stmt))


def change_status(session: Session, order_id: int, new: Status, now: datetime) -> Order:
    order = get_order(session, order_id)
    old = Status(order.status)
    check_transition(old, new)
    order.status = new.value
    order.updated_at = now
    session.add(
        OrderStatusHistory(
            order_id=order.id, from_status=old.value, to_status=new.value, changed_at=now
        )
    )
    session.commit()
    return order


def history(session: Session, order_id: int) -> list[OrderStatusHistory]:
    stmt = (
        select(OrderStatusHistory)
        .where(OrderStatusHistory.order_id == order_id)
        .order_by(OrderStatusHistory.id.asc())
    )
    return list(session.scalars(stmt))
