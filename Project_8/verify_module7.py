"""Локальная демонстрация модуля 7. Запускать только на своём стенде."""

import argparse
import json
import math
import subprocess
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent
API = "http://127.0.0.1:8080"
PROM = "http://127.0.0.1:9090"
JAEGER = "http://127.0.0.1:16686"
CATALOG = "/api/catalog/products/1"
REPLICAS = ("catalog-service", "catalog-service-2", "catalog-service-3")


def request(base, path, body=None):
    payload = json.dumps(body).encode() if body is not None else None
    req = Request(base + path, data=payload, headers={"Content-Type": "application/json"})
    started = time.perf_counter()
    try:
        with urlopen(req, timeout=5) as response:
            data = response.read()
            status = response.status
    except HTTPError as exc:
        with exc:
            data, status = exc.read(), exc.code
    except (TimeoutError, URLError):
        data, status = b"", 0
    elapsed_ms = (time.perf_counter() - started) * 1000
    try:
        return status, json.loads(data), elapsed_ms
    except ValueError:
        return status, None, elapsed_ms


def compose(*args):
    subprocess.run(["docker", "compose", *args], cwd=ROOT, check=True)


def wait_for(check, seconds=35):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        value = check()
        if value:
            return value
        time.sleep(1)
    raise RuntimeError(f"Условие не выполнено за {seconds} с: {check.__name__}")


def prom(query):
    status, data, _ = request(PROM, "/api/v1/query?" + urlencode({"query": query}))
    if status != 200:
        return []
    return data["data"]["result"]


def target_is_up(target, expected):
    return any(float(row["value"][1]) == expected for row in prom(f'up{{instance="{target}"}}'))


def measure(seconds, rate, order_path):
    paths = (CATALOG, CATALOG, CATALOG, order_path)
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=12) as pool:
        jobs = []
        for i in range(seconds * rate):
            time.sleep(max(0, started + i / rate - time.perf_counter()))
            jobs.append(pool.submit(request, API, paths[i % len(paths)]))
        time.sleep(max(0, started + seconds - time.perf_counter()))
        responses = [job.result() for job in jobs]
    elapsed = time.perf_counter() - started
    times = sorted(result[2] for result in responses)
    codes = Counter(result[0] for result in responses)
    ok = sum(count for code, count in codes.items() if 200 <= code < 300)
    return {
        "requests": len(times), "seconds": round(elapsed, 2),
        "rps": round(len(times) / elapsed, 2), "ok_rps": round(ok / elapsed, 2),
        "error_pct": round(100 * (len(times) - ok) / len(times), 2),
        "p95_ms": round(times[math.ceil(0.95 * len(times)) - 1], 2),
        "codes": dict(codes),
    }


def trace_with_operations(service, operations, order_id=None):
    status, body, _ = request(JAEGER, "/api/traces?" + urlencode({
        "service": service, "limit": 20, "lookback": "1h",
    }))
    if status == 200:
        for trace in body["data"]:
            spans = {span["operationName"] for span in trace["spans"]}
            order_matches = order_id is None or any(
                tag["key"] == "order.id" and str(tag["value"]) == str(order_id)
                for span in trace["spans"] for tag in span["tags"]
            )
            if order_matches and operations <= spans:
                return trace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full-outage", action="store_true", help="Также проверить circuit breaker при остановке всего каталога")
    parser.add_argument("--seconds", type=int, default=16, help="Длительность каждой фазы")
    parser.add_argument("--output", type=Path, default=ROOT / "results" / "latest",
                        help="Куда записать JSON нового прогона")
    args = parser.parse_args()
    if args.seconds < 1:
        parser.error("--seconds должно быть положительным")

    compose("exec", "-T", "catalog-service", "python", "-m", "app.seed")
    compose("exec", "-T", "users-service", "python", "-m", "app.seed")
    wait_for(lambda: request(API, CATALOG)[0] == 200)
    wait_for(lambda: all(target_is_up(replica + ":8002", 1) for replica in REPLICAS))
    status, order, _ = request(API, "/api/orders/", {
        "user_id": 1, "items": [{"product_id": 1, "quantity": 1, "price": 10}],
    })
    if status != 201:
        raise RuntimeError(f"Не удалось создать заказ: {status}, {order}")
    path = f"/api/order-details/{order['order_id']}"
    result = {"order_id": order["order_id"], "chaos": {}, "start_ms": int(time.time() * 1000)}
    wait_for(lambda: request(API, path)[0] == 200)
    wait_for(lambda: (response := request(API, path))[0] == 200
             and response[1]["order"]["status"] != "pending")

    result["chaos"]["before"] = measure(args.seconds, 20, path)
    try:
        compose("stop", "catalog-service-2")
        wait_for(lambda: target_is_up("catalog-service-2:8002", 0))
        result["chaos"]["during"] = measure(args.seconds, 20, path)
    finally:
        compose("start", "catalog-service-2")
    wait_for(lambda: target_is_up("catalog-service-2:8002", 1))
    result["chaos"]["after"] = measure(args.seconds, 20, path)
    time.sleep(1)
    with ThreadPoolExecutor(max_workers=40) as pool:
        result["rate_limit"] = dict(Counter(pool.map(
            lambda _: request(API, CATALOG)[0], range(100),
        )))
    if result["rate_limit"].get(429, 0) == 0:
        raise RuntimeError("В серии запросов нет HTTP 429")

    if args.full_outage:
        try:
            compose("stop", *REPLICAS)
            samples = [request(API, path) for _ in range(5)]
            wait_for(lambda: any(
                float(row["value"][1]) == 2 for row in prom("circuit_breaker_state")
            ))
            result["breaker"] = {
                "open_statuses": [code for code, _, _ in samples],
                "degraded": all(code == 200 and body and body.get("degraded") for code, body, _ in samples),
                "last_ms": round(samples[-1][2], 2),
            }
        finally:
            compose("start", *REPLICAS)
        wait_for(lambda: target_is_up("catalog-service:8002", 1))
        wait_for(lambda: (response := request(API, path))[0] == 200 and not response[1]["degraded"])
        wait_for(lambda: any(
            float(row["value"][1]) == 0 for row in prom("circuit_breaker_state")
        ))
        result["breaker"]["closed_after_recovery"] = True

    result["order_status"] = request(API, path)[1]["order"]["status"]
    result["end_ms"] = int(time.time() * 1000)
    traces = {
        "gateway": wait_for(lambda: trace_with_operations("gateway", {"catalog.lookup"})),
        "saga": wait_for(lambda: trace_with_operations("saga-worker", {"order.saga"}, order["order_id"])),
    }
    results = args.output
    results.mkdir(parents=True, exist_ok=True)
    for label, trace in traces.items():
        result[f"{label}_trace_id"] = trace["traceID"]
        (results / f"{label}_trace.json").write_text(json.dumps(trace, indent=2), encoding="utf-8")
    (results / "module7.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    before, during = (result["chaos"][key] for key in ("before", "during"))
    if during["error_pct"] >= 5 or during["ok_rps"] < before["ok_rps"] * 0.9:
        raise SystemExit(f"Гипотеза не подтвердилась: см. {results / 'module7.json'}")
    if args.full_outage and not result["breaker"]["degraded"]:
        raise SystemExit("Gateway не вернул все ожидаемые частичные ответы")


if __name__ == "__main__":
    main()
