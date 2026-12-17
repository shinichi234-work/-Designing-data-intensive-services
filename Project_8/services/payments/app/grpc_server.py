import asyncio
import os
import random
from decimal import Decimal

from grpc import aio

from app.database import async_session_factory, create_tables
from app.generated import payments_pb2, payments_pb2_grpc
from app.models import Base, Payment

FAIL_RATE = float(os.getenv("PAYMENT_FAIL_RATE", "0.05"))


class PaymentServicer(payments_pb2_grpc.PaymentServiceServicer):
    async def Charge(self, request, context):
        async with async_session_factory() as db:
            async with db.begin():
                payment = await db.get(Payment, request.idempotency_key)
                if payment:
                    if payment.status == "charged":
                        return payments_pb2.ChargeResponse(
                            success=True, message="Already charged"
                        )
                    return payments_pb2.ChargeResponse(
                        success=False, message=f"Payment {payment.status}"
                    )
                declined = random.random() < FAIL_RATE
                db.add(
                    Payment(
                        idempotency_key=request.idempotency_key,
                        user_id=request.user_id,
                        amount=Decimal(request.amount),
                        status="failed" if declined else "charged",
                    )
                )
                if declined:
                    return payments_pb2.ChargeResponse(
                        success=False, message="Card declined"
                    )
                return payments_pb2.ChargeResponse(
                    success=True, message=f"Charged {request.amount}"
                )

    async def Refund(self, request, context):
        async with async_session_factory() as db:
            async with db.begin():
                payment = await db.get(Payment, request.idempotency_key)
                if payment and payment.status == "charged":
                    payment.status = "refunded"
                return payments_pb2.RefundResponse(success=True)


async def serve():
    await create_tables(Base)
    server = aio.server()
    payments_pb2_grpc.add_PaymentServiceServicer_to_server(
        PaymentServicer(), server
    )
    server.add_insecure_port("[::]:50051")
    await server.start()
    print("gRPC payments service listening on :50051")
    await server.wait_for_termination()


if __name__ == "__main__":
    from observability import setup_tracing

    setup_tracing()
    asyncio.run(serve())
