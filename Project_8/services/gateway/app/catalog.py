import logging
import os

import httpx
import pybreaker
from opentelemetry import trace

from observability import BREAKER_STATE, DEGRADED


logger = logging.getLogger(__name__)
service = "catalog-service"
base_url = os.getenv("CATALOG_HTTP_URL", "http://nginx/internal/catalog")


class BreakerMetrics(pybreaker.CircuitBreakerListener):
    def state_change(self, cb, old_state, new_state):
        state = new_state.name
        BREAKER_STATE.labels(service).set({"closed": 0, "half-open": 1, "open": 2}[state])
        logger.warning("catalog circuit breaker: %s -> %s", old_state.name, state)


BREAKER_STATE.labels(service).set(0)
DEGRADED.labels(service)
breaker = pybreaker.CircuitBreaker(fail_max=3, reset_timeout=10, listeners=[BreakerMetrics()])
client = httpx.Client(timeout=1.0, limits=httpx.Limits(max_connections=10))


def _read_products(product_ids):
    response = client.post(f"{base_url}/products/batch", json=product_ids)
    if response.status_code >= 500:
        response.raise_for_status()
    return response.json() if response.is_success else []


def products_for_order(product_ids):
    # FastAPI передаёт этот синхронный вызов в пул потоков.
    with trace.get_tracer(__name__).start_as_current_span("catalog.lookup") as span:
        try:
            products = breaker.call(_read_products, product_ids)
        except (pybreaker.CircuitBreakerError, httpx.HTTPError):
            DEGRADED.labels(service).inc()
            logger.warning("Каталог недоступен: возвращаем данные заказа без товаров")
            span.set_attribute("gateway.degraded", True)
            return [None for _ in product_ids], True
        by_id = {product["id"]: product for product in products}
        return [by_id.get(product_id) for product_id in product_ids], False
