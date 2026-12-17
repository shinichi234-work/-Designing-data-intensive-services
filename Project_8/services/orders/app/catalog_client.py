import grpc
from grpc import aio

from app.generated import catalog_pb2, catalog_pb2_grpc


class CatalogClient:
    """Клиент для общения с catalog-service."""

    def __init__(self, host: str = "catalog-service:50051"):
        self.host = host
        self.channel = None
        self.stub = None

    async def __aenter__(self):
        self.channel = aio.insecure_channel(self.host)
        self.stub = catalog_pb2_grpc.CatalogServiceStub(self.channel)
        return self

    async def __aexit__(self, exc_type, exc, tb):
        await self.channel.close()

    async def get_product(self, product_id: int):
        try:
            return await self.stub.GetProduct(
                catalog_pb2.GetProductRequest(id=product_id),
                timeout=5.0,
            )
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.NOT_FOUND:
                return None
            raise

    async def list_products(self, limit: int = 100, offset: int = 0):
        return await self.stub.ListProducts(
            catalog_pb2.ListProductsRequest(limit=limit, offset=offset),
            timeout=5.0,
        )

    async def reserve_stock(self, product_id: int, quantity: int, order_id: str):
        return await self.stub.ReserveStock(
            catalog_pb2.ReserveStockRequest(
                product_id=product_id, quantity=quantity, order_id=order_id,
            ),
            timeout=5.0,
        )

    async def release_stock(self, product_id: int, quantity: int, order_id: str):
        return await self.stub.ReleaseStock(
            catalog_pb2.ReleaseStockRequest(
                product_id=product_id, quantity=quantity, order_id=order_id,
            ),
            timeout=5.0,
        )