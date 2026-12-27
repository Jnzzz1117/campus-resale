"""Verify /metrics/ aggregates real requests from the private web container."""

import json
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen
from uuid import uuid4

from prometheus_client.parser import text_string_to_metric_families

ORIGIN = "http://127.0.0.1:8000"
VIEW = "frontend-path"


def fetch(path, request_id=None):
    headers = {"X-Forwarded-Proto": "https"}
    if request_id is not None:
        headers["X-Request-ID"] = request_id
    with urlopen(Request(ORIGIN + path, headers=headers), timeout=12) as response:
        if request_id is not None:
            assert response.headers["X-Request-ID"] == request_id
        return response.read()


def sample():
    text = fetch("/metrics/").decode()
    return sum(
        row.value
        for group in text_string_to_metric_families(text)
        for row in group.samples
        if row.name == "shiji_http_requests_total"
        and row.labels == {"method": "GET", "view": VIEW, "status": "200"}
    )


def main():
    before = sample()
    request_ids = [uuid4().hex for _ in range(24)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda key: fetch("/app/metrics-proof/", key), request_ids))
    after = sample()
    print(
        json.dumps(
            {
                "before": before,
                "after": after,
                "delta": after - before,
                "requests": len(request_ids),
                "request_ids": request_ids,
            }
        )
    )
    if after - before != len(request_ids):
        raise RuntimeError("Aggregated request counter differs from the requests sent")


if __name__ == "__main__":
    main()
