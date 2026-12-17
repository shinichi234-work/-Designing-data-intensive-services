import asyncio

from sqlalchemy import func, select

from app.database import async_session_factory, create_tables
from app.models import Base, User


async def seed_users():
    await create_tables(Base)
    async with async_session_factory() as session:
        count = (await session.execute(select(func.count(User.id)))).scalar()
        if count > 0:
            print("БД пользователей уже заполнена, пропускаем сидинг.")
            return
        session.add_all(
            User(name=f"user_{i}", email=f"user_{i}@example.com")
            for i in range(1, 1001)
        )
        await session.commit()
        print("✓ Создано пользователей: 1000")


if __name__ == "__main__":
    asyncio.run(seed_users())