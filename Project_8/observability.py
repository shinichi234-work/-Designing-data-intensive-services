import json
import logging
import os
import time
from datetime import datetime, timezone

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.grpc import (
    GrpcAioInstrumentorClient,
    GrpcAioInstrumentorServer,
)
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.responses import Response


REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "path", "status"])
DURATION = Histogram(
    "http_request_duration_seconds", "HTTP request duration", ["method", "path"],
)
IN_FLIGHT = Gauge("http_requests_in_flight", "HTTP requests in flight")
BREAKER_STATE = Gauge("circuit_breaker_state", "0=closed, 1=half-open, 2=open", ["service"])
DEGRADED = Counter("gateway_degraded_total", "Partial Gateway responses", ["service"])


class JsonFormatter(logging.Formatter):
    def format(self, record):
        context = trace.get_current_span().get_span_context()
        data = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "service": os.getenv("OTEL_SERVICE_NAME", "shop"),
            "level": record.levelname,
            "message": record.getMessage(),
        }
        if context.is_valid:
            data["trace_id"] = f"{context.trace_id:032x}"
        if record.exc_info and record.exc_info[0]:
            data["exception"] = self.formatException(record.exc_info)
        return json.dumps(data, ensure_ascii=False)

def setup_tracing():
    name = os.getenv("OTEL_SERVICE_NAME", "shop")
    provider = TracerProvider(resource=Resource.create({"service.name": name}))
    if os.getenv("TRACING_ENABLED", "true").lower() == "true":
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(
            endpoint=os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4317"),
            insecure=True,
        )))
    trace.set_tracer_provider(provider)
    HTTPXClientInstrumentor().instrument()
    GrpcAioInstrumentorClient().instrument()
    GrpcAioInstrumentorServer().instrument()
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)


def instrument_app(app):
    setup_tracing()

    @app.middleware("http")
    async def measure(request, call_next):
        if request.url.path in {"/metrics", "/metrics/", "/health"}:
            return await call_next(request)
        started = time.perf_counter()
        status = 500
        IN_FLIGHT.inc()
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            IN_FLIGHT.dec()
            route = request.scope.get("route")
            path = getattr(route, "path", "unmatched")
            REQUESTS.labels(request.method, path, status).inc()
            DURATION.labels(request.method, path).observe(time.perf_counter() - started)

    # Exact /metrics path without a redirect from /metrics to /metrics/.
    @app.get("/metrics", include_in_schema=False)
    async def get_metrics():
        return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})

    FastAPIInstrumentor.instrument_app(app, excluded_urls="/metrics|/health")
