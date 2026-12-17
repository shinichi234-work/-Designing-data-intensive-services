import asyncio
import os

import httpx
from fastapi import FastAPI, HTTPException
from starlette.concurrency import run_in_threadpool

from app.catalog import products_for_order
from observability import instrument_app

app = FastAPI()
instrument_app(app)

ORDERS_URL = os.getenv("ORDERS_URL", "http://orders-service:8003")
USERS_URL = os.getenv("USERS_URL", "http://users-service:8001")


async def fetch_json(client: httpx.AsyncClient, url: str):
    try:
        response = await client.get(url)
    except httpx.HTTPError:
        return None
    return response.json() if response.status_code == 200 else None


@app.get("/api/order-details/{order_id}")
async def get_order_details(order_id: int):
    """Агрегирует данные из 3 сервисов в один ответ."""
    async with httpx.AsyncClient(timeout=5.0) as client:
        try:
            order_resp = await client.get(f"{ORDERS_URL}/orders/{order_id}")
        except httpx.RequestError as exc:
            raise HTTPException(503, "Orders service unavailable") from exc
        if order_resp.status_code == 404:
            raise HTTPException(404, "Order not found")
        if not order_resp.is_success:
            raise HTTPException(503, "Orders service unavailable")
        order = order_resp.json()

        # Параллельно запрашиваем user и products
        async with asyncio.TaskGroup() as tg:
            user_task = tg.create_task(
                fetch_json(client, f"{USERS_URL}/users/{order['user_id']}")
            )
            products_task = tg.create_task(run_in_threadpool(
                products_for_order, [item["product_id"] for item in order["items"]]
            ))

        products, catalog_degraded = products_task.result()
        return {
            "order": order,
            "user": user_task.result(),
            "products": products,
            "degraded": catalog_degraded or user_task.result() is None,
        }
