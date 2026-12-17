from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from observability import instrument_app
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import create_tables, get_db
from app.models import Base, User


@asynccontextmanager
async def lifespan(app: FastAPI):
    await create_tables(Base)
    yield


app = FastAPI(lifespan=lifespan)
instrument_app(app)


def user_to_dict(user: User) -> dict:
    return {"id": user.id, "email": user.email, "name": user.name}


@app.get("/health")
async def health():
    return {"status": "ok", "service": "users"}


@app.get("/users")
@app.get("/users/")
async def list_users(
    limit: int = 50, offset: int = 0, db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(User).order_by(User.id).limit(limit).offset(offset)
    )
    return [user_to_dict(u) for u in result.scalars().all()]


@app.get("/users/{user_id}")
async def get_user(user_id: int, db: AsyncSession = Depends(get_db)):
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user_to_dict(user)
