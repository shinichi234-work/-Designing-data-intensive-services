FROM python:3.12-slim AS builder

ARG SERVICE
WORKDIR /build

COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt
ENV PYTHONPATH=/install/lib/python3.12/site-packages

COPY proto ./proto
COPY services/${SERVICE}/ .
COPY observability.py .

RUN mkdir -p app/generated \
    && touch app/generated/__init__.py \
    && python -m grpc_tools.protoc -I proto \
        --python_out=app/generated --grpc_python_out=app/generated \
        proto/catalog.proto proto/payments.proto \
    && sed -i -E 's/^import (\w+_pb2) as/from app.generated import \1 as/' app/generated/*_pb2_grpc.py

FROM python:3.12-slim AS runtime

WORKDIR /app

COPY --from=builder /install /usr/local
COPY --from=builder /build /app

RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app

USER 10001
