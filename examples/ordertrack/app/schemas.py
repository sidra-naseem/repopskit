"""Pydantic schemas."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class Status(StrEnum):
    created = "created"
    paid = "paid"
    shipped = "shipped"
    delivered = "delivered"
    cancelled = "cancelled"


class OrderCreate(BaseModel):
    customer_email: EmailStr
    sku: str = Field(min_length=1, max_length=64)
    quantity: int = Field(ge=1, le=1000, strict=True)
    unit_price_cents: int = Field(ge=0, strict=True)


class StatusUpdate(BaseModel):
    status: Status


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_email: str
    sku: str
    quantity: int
    unit_price_cents: int
    total_cents: int
    status: Status
    created_at: datetime
    updated_at: datetime
