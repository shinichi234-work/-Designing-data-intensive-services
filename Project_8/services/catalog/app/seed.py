import asyncio
import random

from sqlalchemy import func, select

from app.database import async_session_factory, create_tables
from app.models import Base, Product

CATEGORIES = ["electronics", "books", "clothes", "home", "sports"]


async def seed_products():
    await create_tables(Base)
    async with async_session_factory() as session:
        count = (await session.execute(select(func.count(Product.id)))).scalar()
        if count > 0:
            print("БД каталога уже заполнена, пропускаем сидинг.")
            return
        session.add_all(
            Product(
                sku=f"SKU-{i:05d}",
                name=f"Product {i}",
                description=f"Description of product {i}",
                price=round(random.uniform(10.0, 1000.0), 2),
                stock=random.randint(100, 1000),
                category=random.choice(CATEGORIES),
            )
            for i in range(1, 501)
        )
        await session.commit()
        print("✓ Создано товаров: 500")


if __name__ == "__main__":
    asyncio.run(seed_products())