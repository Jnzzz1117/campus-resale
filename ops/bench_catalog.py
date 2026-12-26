"""Repeatable loopback benchmark for Redis on the public catalog API."""
import argparse
import json
import http.client
import statistics
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

PATH = "/api/v1/listings/?category=electronics&sort=recent"


def run_load(base, users, total, bypass):
    endpoint = base + PATH + ("&cache=off" if bypass else "")
    url = urlsplit(endpoint)
    connection_state = threading.local()
    connections = []

    def request():
        clock = time.perf_counter()
        try:
            if not hasattr(connection_state, "http"):
                connection_state.http = http.client.HTTPConnection(url.hostname, url.port, timeout=8)
                connections.append(connection_state.http)
            connection_state.http.request("GET", url.path + "?" + url.query)
            response = connection_state.http.getresponse()
            body = json.loads(response.read())
            if response.status != 200 or not isinstance(body.get("results"), list):
                raise ValueError("Unexpected payload")
            latency = (time.perf_counter() - clock) * 1000
            return latency, response.getheader("X-Shiji-Cache", "unknown"), int(response.getheader("X-Shiji-Catalog-Queries"))
        except (OSError, http.client.HTTPException, ValueError, TypeError):
            return None, "error", 0

    for _ in range(8):
        marker = request()[1]
    expected = "bypass" if bypass else "hit"
    if marker != expected:
        raise SystemExit(f"Expected {expected}, received {marker}; check Redis and benchmark mode.")
    clock = time.perf_counter()
    with ThreadPoolExecutor(max_workers=users) as pool:
        results = list(pool.map(lambda _: request(), range(total)))
    elapsed = time.perf_counter() - clock
    for client in connections:
        client.close()
    timings = sorted(latency for latency, _, _ in results if latency is not None)
    return {
        "requests": total, "successful": len(timings), "elapsed_s": round(elapsed, 3),
        "qps": round(len(timings) / elapsed, 2),
        "p50_ms": round(statistics.median(timings), 2) if timings else None,
        "p95_ms": round(timings[min(len(timings)-1, (len(timings)*95+99)//100-1)], 2) if timings else None,
        "outcomes": dict(Counter(mark for _, mark, _ in results)),
        "catalog_sql_queries": sum(count for _, _, count in results),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8096")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--requests", type=int, default=160)
    parser.add_argument("--output", type=Path, default=Path("bench-results/catalog.json"))
    args = parser.parse_args()
    parsed = urlsplit(args.url)
    if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"} or parsed.path not in {"", "/"}:
        parser.error("Use the local web service URL.")
    if not (1 <= args.workers <= 32 and 10 <= args.requests <= 3000):
        parser.error("Use 1–32 workers and 10–3000 requests per group.")
    base = args.url.rstrip("/")
    results = {"url": base + PATH, "concurrency": args.workers, "cases": {}}
    for label, bypass in [("cache_bypass", True), ("redis_warm", False)]:
        results["cases"][label] = run_load(base, args.workers, args.requests, bypass)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(results, indent=2)
    args.output.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
