import asyncio
import json
import logging
import os
import time
import uuid

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from observability import setup_tracing
from opentelemetry import trace
from opentelemetry.propagate import extract

from app.catalog_client import CatalogClient
from app.database import async_session_factory
from app.models import Order, Outbox, SagaRecord
from app.payment_client import PaymentClient
from app.saga import SagaStatus, create_order_saga

logger = logging.getLogger(__name__)

KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "kafka:29092")
CATALOG_GRPC = os.getenv("CATALOG_GRPC", "catalog-service:50051")
PAYMENTS_GRPC = os.getenv("PAYMENTS_GRPC", "payments-service:50051")
TOPIC = "order.created"
DLQ_TOPIC = "order.dlq"
MAX_ATTEMPTS = 3


async def handle_order_created(event: dict, catalog, payments) -> None:
    order_id = event["order_id"]
    async with async_session_factory() as session:
        order = await session.get(Order, order_id)
        if order is None or order.status != "pending":
            return
        order_data = {
            "order_id": order.id,
            "user_id": order.user_id,
            "amount": str(order.total),
            "items": [
                {"product_id": i.product_id, "quantity": i.quantity}
                for i in order.items
            ],
        }

    tracer = trace.get_tracer(__name__)
    with tracer.start_as_current_span(
        "order.saga", context=extract(event.get("trace_context", {}))
    ) as span:
        span.set_attribute("order.id", order_id)
        result = await create_order_saga(order_data, catalog, payments)
        span.set_attribute("saga.status", result.status.value)
    completed = result.status == SagaStatus.COMPLETED

    async with async_session_factory() as session:
        async with session.begin():
            order = await session.get(Order, order_id, with_for_update=True)
            if order.status != "pending":
                return
            order.status = "confirmed" if completed else "cancelled"
            session.add(
                Outbox(
                    topic="order.paid" if completed else "order.compensated",
                    partition_key=str(order.user_id),
                    payload={
                        "event_id": str(uuid.uuid4()),
                        "order_id": order.id,
                        "user_id": order.user_id,
                        "total": float(order.total),
                        "saga_id": result.saga_id,
                        "error": result.error,
                        "timestamp": time.time(),
                    },
                    published=False,
                )
            )
            session.add(
                SagaRecord(
                    id=result.saga_id,
                    type="order_creation",
                    status=result.status.value,
                    context=order_data,
                    completed_steps=result.completed_steps,
                    error=result.error,
                )
            )
    logger.info(f"Order {order_id}: {result.status.value}")


async def run() -> None:
    consumer = AIOKafkaConsumer(
        TOPIC,
        bootstrap_servers=KAFKA_BOOTSTRAP,
        group_id="saga-orchestrator",
        auto_offset_reset="earliest",
        enable_auto_commit=False,
    )
    dlq = AIOKafkaProducer(bootstrap_servers=KAFKA_BOOTSTRAP, acks="all")
    await consumer.start()
    await dlq.start()
    logger.info("Saga orchestrator started")
    try:
        async with CatalogClient(CATALOG_GRPC) as catalog, \
                PaymentClient(PAYMENTS_GRPC) as payments:
            async for msg in consumer:
                event = json.loads(msg.value.decode())
                for attempt in range(1, MAX_ATTEMPTS + 1):
                    try:
                        await handle_order_created(event, catalog, payments)
                        break
                    except Exception as exc:
                        logger.error(f"Error ({attempt}/{MAX_ATTEMPTS}): {exc!r}")
                        await asyncio.sleep(0.5 * attempt)
                else:
                    await dlq.send_and_wait(DLQ_TOPIC, value=msg.value, key=msg.key)
                await consumer.commit()
    finally:
        await consumer.stop()
        await dlq.stop()


if __name__ == "__main__":
    setup_tracing()
    asyncio.run(run())
