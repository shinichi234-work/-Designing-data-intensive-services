from grpc import aio

from app.generated import payments_pb2, payments_pb2_grpc


class PaymentClient:
    def __init__(self, host: str = "payments-service:50051"):
        self.host = host
        self.channel = None
        self.stub = None

    async def __aenter__(self):
        self.channel = aio.insecure_channel(self.host)
        self.stub = payments_pb2_grpc.PaymentServiceStub(self.channel)
        return self

    async def __aexit__(self, exc_type, exc, tb):
        await self.channel.close()

    async def charge(self, user_id: int, amount: str, idempotency_key: str):
        return await self.stub.Charge(
            payments_pb2.ChargeRequest(
                user_id=user_id, amount=amount, idempotency_key=idempotency_key,
            ),
            timeout=5.0,
        )

    async def refund(self, idempotency_key: str):
        return await self.stub.Refund(
            payments_pb2.RefundRequest(idempotency_key=idempotency_key),
            timeout=5.0,
        )