import time
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from observability import instrument_app
from opentelemetry.propagate import inject
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import create_tables, get_db
from app.models import Base, Order, OrderItem, Outbox


@asynccontextmanager
async def lifespan(app: FastAPI):
    await create_tables(Base)
    yield


app = FastAPI(lifespan=lifespan)
instrument_app(app)


class OrderItemIn(BaseModel):
    product_id: int
    price: float = Field(ge=0)
    quantity: int = Field(gt=0)


class OrderIn(BaseModel):
    user_id: int
    items: list[OrderItemIn] = Field(min_length=1)


def order_to_dict(order: Order) -> dict:
    return {
        "id": order.id,
        "user_id": order.user_id,
        "status": order.status,
        "total": str(order.total),
        "items": [
            {
                "product_id": i.product_id,
                "quantity": i.quantity,
                "unit_price": str(i.unit_price),
            }
            for i in order.items
        ],
    }


@app.get("/health")
async def health():
    return {"status": "ok", "service": "orders"}


@app.post("/orders", status_code=201)
@app.post("/orders/", status_code=201)
async def create_order(order_in: OrderIn, db: AsyncSession = Depends(get_db)):
    total = sum(i.price * i.quantity for i in order_in.items)
    order = Order(user_id=order_in.user_id, status="pending", total=total)
    order.items = [
        OrderItem(
            product_id=i.product_id, quantity=i.quantity, unit_price=i.price
        )
        for i in order_in.items
    ]
    db.add(order)
    await db.flush()

    trace_context = {}
    inject(trace_context)
    db.add(
        Outbox(
            topic="order.created",
            partition_key=str(order.user_id),
            payload={
                "event_id": str(uuid.uuid4()),
                "trace_context": trace_context,
                "order_id": order.id,
                "user_id": order.user_id,
                "total": float(total),
                "items": [
                    {"product_id": i.product_id, "quantity": i.quantity}
                    for i in order_in.items
                ],
                "status": "created",
                "timestamp": time.time(),
            },
            published=False,
        )
    )
    await db.commit()
    return {"order_id": order.id, "status": "pending"}


@app.get("/orders/{order_id}")
async def get_order(order_id: int, db: AsyncSession = Depends(get_db)):
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order_to_dict(order)
