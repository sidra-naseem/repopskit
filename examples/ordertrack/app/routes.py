"""JSON API."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app import service
from app.deps import get_now, get_session
from app.schemas import OrderCreate, OrderOut, Status, StatusUpdate
from app.state_machine import InvalidTransition

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/orders", status_code=201, response_model=OrderOut)
def create_order(data: OrderCreate, session: SessionDep, now: NowDep) -> OrderOut:
    return OrderOut.model_validate(service.create_order(session, data, now))


@router.get("/orders", response_model=list[OrderOut])
def list_orders(
    session: SessionDep,
    status: Status | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[OrderOut]:
    rows = service.list_orders(session, status, limit, offset)
    return [OrderOut.model_validate(r) for r in rows]


@router.get("/orders/{order_id}", response_model=OrderOut)
def get_order(order_id: int, session: SessionDep) -> OrderOut:
    try:
        return OrderOut.model_validate(service.get_order(session, order_id))
    except service.OrderNotFound:
        raise HTTPException(404, "order not found") from None


@router.patch("/orders/{order_id}/status", response_model=OrderOut)
def update_status(order_id: int, body: StatusUpdate, session: SessionDep, now: NowDep) -> OrderOut:
    try:
        return OrderOut.model_validate(service.change_status(session, order_id, body.status, now))
    except service.OrderNotFound:
        raise HTTPException(404, "order not found") from None
    except InvalidTransition as exc:
        raise HTTPException(409, str(exc)) from None
