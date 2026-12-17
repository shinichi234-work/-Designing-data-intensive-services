from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from observability import instrument_app
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import create_tables, get_db
from app.grpc_server import start_grpc
from app.models import Base, Product


@asynccontextmanager
async def lifespan(app: FastAPI):
    await create_tables(Base)
    server = await start_grpc()
    yield
    await server.stop(5)


app = FastAPI(lifespan=lifespan)
instrument_app(app)


def product_to_dict(p: Product) -> dict:
    return {
        "id": p.id,
        "sku": p.sku,
        "name": p.name,
        "price": str(p.price),
        "stock": p.stock,
        "category": p.category,
        "description": p.description,
    }


@app.get("/health")
async def health():
    return {"status": "ok", "service": "catalog"}


@app.get("/products")
async def list_products(
    limit: int = 100, offset: int = 0, db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(Product).order_by(Product.id).limit(limit).offset(offset)
    )
    return [product_to_dict(p) for p in result.scalars().all()]


@app.get("/products/{product_id}")
async def get_product(product_id: int, db: AsyncSession = Depends(get_db)):
    product = await db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product_to_dict(product)


@app.post("/products/batch")
async def get_products_batch(
    product_ids: list[int], db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Product).where(Product.id.in_(product_ids)))
    return [product_to_dict(p) for p in result.scalars().all()]
