import asyncio
import json
import logging
import os
from datetime import datetime, timezone

from aiokafka import AIOKafkaProducer
from sqlalchemy import select

from app.database import async_session_factory
from app.models import Outbox

logger = logging.getLogger(__name__)


class OutboxPublisher:
    """Читает outbox-таблицу и публикует события в Kafka."""

    def __init__(self, bootstrap_servers: str, poll_interval: float = 0.1):
        self.bootstrap_servers = bootstrap_servers
        self.poll_interval = poll_interval
        self.producer = None

    async def start(self):
        self.producer = AIOKafkaProducer(
            bootstrap_servers=self.bootstrap_servers,
            acks="all",
            enable_idempotence=True,
        )
        await self.producer.start()
        logger.info("Outbox publisher started")

    async def stop(self):
        if self.producer:
            await self.producer.stop()

    async def run(self):
        """Главный цикл."""
        while True:
            try:
                published = await self._publish_batch()
            except Exception as e:
                logger.error(f"Outbox publish error: {e}")
                published = 0
            if published == 0:
                await asyncio.sleep(self.poll_interval)

    async def _publish_batch(self) -> int:
        async with async_session_factory() as db:
            async with db.begin():
                # FOR UPDATE SKIP LOCKED — несколько publisher'ов не блокируют друг друга
                result = await db.execute(
                    select(Outbox)
                    .where(Outbox.published.is_(False))
                    .order_by(Outbox.id)
                    .limit(100)
                    .with_for_update(skip_locked=True)
                )
                rows = result.scalars().all()

                for row in rows:
                    key = row.partition_key.encode() if row.partition_key else None
                    value = json.dumps(row.payload).encode()

                    await self.producer.send_and_wait(
                        row.topic,
                        value=value,
                        key=key,
                    )

                    row.published = True
                    row.published_at = datetime.now(timezone.utc)

                if rows:
                    logger.info(f"Published {len(rows)} events")
                return len(rows)


async def main():
    logging.basicConfig(level=logging.INFO)
    publisher = OutboxPublisher(
        bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP", "kafka:29092")
    )
    await publisher.start()
    try:
        await publisher.run()
    finally:
        await publisher.stop()


if __name__ == "__main__":
    asyncio.run(main())