import grpc
from grpc import aio
from sqlalchemy import select

from app.database import async_session_factory
from app.generated import catalog_pb2, catalog_pb2_grpc
from app.models import Product, Reservation


def to_proto(product: Product) -> catalog_pb2.Product:
    return catalog_pb2.Product(
        id=product.id,
        sku=product.sku,
        name=product.name,
        price=str(product.price),
        stock=product.stock,
    )


class CatalogServicer(catalog_pb2_grpc.CatalogServiceServicer):
    """gRPC-реализация сервиса каталога."""

    async def GetProduct(self, request, context):
        async with async_session_factory() as db:
            product = await db.get(Product, request.id)
            if not product:
                await context.abort(grpc.StatusCode.NOT_FOUND, "Product not found")
            return to_proto(product)

    async def ListProducts(self, request, context):
        async with async_session_factory() as db:
            result = await db.execute(
                select(Product)
                .order_by(Product.id)
                .limit(request.limit)
                .offset(request.offset)
            )
            products = result.scalars().all()
            return catalog_pb2.ListProductsResponse(
                products=[to_proto(p) for p in products],
                total=len(products),
            )

    async def ReserveStock(self, request, context):
        """Резервирует stock под заказ."""
        async with async_session_factory() as db:
            async with db.begin():
                reservation = await db.get(
                    Reservation, (request.order_id, request.product_id)
                )
                if reservation and reservation.status == "reserved":
                    return catalog_pb2.ReserveStockResponse(
                        success=True, message="Already reserved"
                    )
                product = await db.get(
                    Product, request.product_id, with_for_update=True
                )
                if not product:
                    return catalog_pb2.ReserveStockResponse(
                        success=False, message="Product not found"
                    )
                if product.stock < request.quantity:
                    return catalog_pb2.ReserveStockResponse(
                        success=False, message="Insufficient stock"
                    )
                product.stock -= request.quantity
                if reservation:
                    reservation.quantity = request.quantity
                    reservation.status = "reserved"
                else:
                    db.add(
                        Reservation(
                            order_id=request.order_id,
                            product_id=request.product_id,
                            quantity=request.quantity,
                            status="reserved",
                        )
                    )
                return catalog_pb2.ReserveStockResponse(
                    success=True, message=f"Reserved {request.quantity}"
                )

    async def ReleaseStock(self, request, context):
        """Компенсирующая транзакция: возвращает stock."""
        async with async_session_factory() as db:
            async with db.begin():
                reservation = await db.get(
                    Reservation, (request.order_id, request.product_id)
                )
                if reservation and reservation.status == "reserved":
                    product = await db.get(
                        Product, request.product_id, with_for_update=True
                    )
                    if product:
                        product.stock += reservation.quantity
                    reservation.status = "released"
                return catalog_pb2.ReleaseStockResponse(success=True)


async def start_grpc() -> aio.Server:
    server = aio.server()
    catalog_pb2_grpc.add_CatalogServiceServicer_to_server(
        CatalogServicer(), server
    )
    server.add_insecure_port("[::]:50051")
    await server.start()
    print("gRPC catalog service listening on :50051")
    return server