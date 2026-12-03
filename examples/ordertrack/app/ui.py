"""HTML UI (Jinja2 + htmx partials)."""

from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app import service
from app.deps import get_now, get_session
from app.schemas import Status
from app.state_machine import InvalidTransition, next_states

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
templates.env.globals["next_states"] = next_states
templates.env.globals["Status"] = Status

router = APIRouter()
SessionDep = Annotated[Session, Depends(get_session)]
NowDep = Annotated[datetime, Depends(get_now)]


@router.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "index.html", {})


@router.get("/ui/orders", response_class=HTMLResponse)
def orders_partial(request: Request, session: SessionDep) -> HTMLResponse:
    orders = service.list_orders(session, limit=100)
    return templates.TemplateResponse(request, "_orders.html", {"orders": orders})


@router.post("/ui/orders/{order_id}/status", response_class=HTMLResponse)
def change_status(
    request: Request,
    order_id: int,
    status: Annotated[Status, Form()],
    session: SessionDep,
    now: NowDep,
) -> HTMLResponse:
    code = 200
    error = None
    try:
        order = service.change_status(session, order_id, status, now)
    except service.OrderNotFound:
        raise HTTPException(404, "order not found") from None
    except InvalidTransition as exc:
        order = service.get_order(session, order_id)
        error = str(exc)
        code = 409
    return templates.TemplateResponse(
        request, "_order_row.html", {"order": order, "error": error}, status_code=code
    )
