"""Repeatable loopback benchmark for Redis on the public catalog API."""

import argparse
import http.client
import json
import math
import os
import platform
import statistics
import subprocess
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

PATH = "/api/v1/listings/?category=electronics&sort=recent"
CASES = ("cache_bypass", "redis_warm")
METRICS = ("p50_ms", "p95_ms", "p99_ms", "qps", "successful", "catalog_sql_queries")


def machine_info():
    info = {
        "os": platform.platform(),
        "cpu_model": platform.processor() or None,
        "physical_cores": None,
        "logical_cores": os.cpu_count(),
        "memory_gib": None,
    }
    if platform.system() == "Windows":
        command = """
        $cpus = @(Get-CimInstance Win32_Processor -ErrorAction Stop)
        $system = Get-CimInstance Win32_ComputerSystem -ErrorAction Stop
        [pscustomobject]@{
            cpu_model = (($cpus | Select-Object -ExpandProperty Name -Unique) -join ', ').Trim()
            physical_cores = ($cpus | Measure-Object NumberOfCores -Sum).Sum
            logical_cores = ($cpus | Measure-Object NumberOfLogicalProcessors -Sum).Sum
            memory_gib = [math]::Round($system.TotalPhysicalMemory / 1GB, 2)
        } | ConvertTo-Json -Compress
        """
        try:
            output = subprocess.check_output(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                text=True,
                timeout=20,
            )
            info.update(json.loads(output))
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            info["hardware_query_error"] = type(exc).__name__
    return info


def catalog_request(client, path, headers):
    started = time.perf_counter()
    client.request("GET", path, headers=headers)
    response = client.getresponse()
    data = json.loads(response.read())
    if response.status != 200 or not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise ValueError(f"Invalid benchmark response: HTTP {response.status}")
    return (
        (time.perf_counter() - started) * 1000,
        response.getheader("X-Shiji-Cache"),
        int(response.getheader("X-Shiji-Catalog-Queries")),
    )


def run_load(origin, workers, total, bypass):
    headers = {"X-Shiji-Bench-Run": uuid4().hex}
    path = PATH + ("&cache=off" if bypass else "")
    expected = "bypass" if bypass else "hit"
    with_connection = (origin.hostname, origin.port)
    initial = http.client.HTTPConnection(*with_connection, timeout=10)
    try:
        cold_marker = catalog_request(initial, path, headers)[1]
    finally:
        initial.close()
    if cold_marker != ("bypass" if bypass else "miss"):
        raise RuntimeError(f"Unexpected initial cache marker: {cold_marker}")

    starts = []
    gate = threading.Barrier(workers, action=lambda: starts.append(time.perf_counter()), timeout=30)

    def worker(count):
        client = http.client.HTTPConnection(*with_connection, timeout=10)
        try:
            try:
                warm_marker = catalog_request(client, path, headers)[1]
                if warm_marker != expected:
                    raise RuntimeError(f"Expected warm-up marker {expected}, received {warm_marker}")
            except Exception:
                gate.abort()
                raise
            gate.wait()
            results = []
            for _ in range(count):
                try:
                    results.append(catalog_request(client, path, headers))
                except (OSError, http.client.HTTPException, ValueError, TypeError):
                    client.close()
                    results.append((None, "error", 0))
            return results, time.perf_counter()
        finally:
            client.close()

    per_worker, remainder = divmod(total, workers)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(worker, per_worker + (index < remainder)) for index in range(workers)]
        completed = [future.result() for future in futures]
    elapsed = max(finished for _, finished in completed) - starts[0]
    results = [result for batch, _ in completed for result in batch]
    timings = sorted(latency for latency, _, _ in results if latency is not None)

    def percentile(probability):
        return round(timings[math.ceil(len(timings) * probability) - 1], 2) if timings else None

    return {
        "requests": total,
        "successful": len(timings),
        "elapsed_s": round(elapsed, 3),
        "qps": round(len(timings) / elapsed, 2),
        "p50_ms": round(statistics.median(timings), 2) if timings else None,
        "p95_ms": percentile(0.95),
        "p99_ms": percentile(0.99),
        "initial_cache_marker": cold_marker,
        "worker_warmup_requests": workers,
        "outcomes": dict(Counter(mark or "unreported" for _, mark, _ in results)),
        "catalog_sql_queries": sum(count for _, _, count in results),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8096")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--requests", type=int, default=160)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--output", type=Path, default=Path("bench-results/catalog.json"))
    args = parser.parse_args()
    origin = urlsplit(args.url)
    if (
        origin.scheme != "http"
        or origin.hostname not in {"localhost", "127.0.0.1", "::1"}
        or origin.path not in {"", "/"}
        or origin.query
        or origin.fragment
        or origin.username is not None
    ):
        parser.error("Use the local web service URL.")
    if not (1 <= args.workers <= 32 and max(10, args.workers) <= args.requests <= 3000):
        parser.error("Use 1–32 workers and 10–3000 requests per group, at least one per worker.")
    if not 1 <= args.rounds <= 20:
        parser.error("Use 1–20 rounds.")

    results = {
        "measured_at_utc": datetime.now(timezone.utc).isoformat(),
        "url": args.url.rstrip("/") + PATH,
        "machine": machine_info(),
        "concurrency": args.workers,
        "requests_per_case_per_round": args.requests,
        "rounds": [],
    }
    for number in range(1, args.rounds + 1):
        cases = CASES if number % 2 else reversed(CASES)
        measured = {
            case: run_load(origin, args.workers, args.requests, case == "cache_bypass") for case in cases
        }
        results["rounds"].append({"round": number, "cases": measured})

    summary = {}
    for case in CASES:
        summary[case] = {}
        for metric in METRICS:
            values = [trial["cases"][case][metric] for trial in results["rounds"]]
            summary[case][metric] = round(statistics.median(values), 2) if None not in values else None
    results["median"] = summary
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result_json = json.dumps(results, indent=2, ensure_ascii=False)
    args.output.write_text(result_json + "\n", encoding="utf-8")
    print(result_json)


if __name__ == "__main__":
    main()
