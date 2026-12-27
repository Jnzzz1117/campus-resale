"""Run the three fixed tiers against the local Compose demo, saving compact results."""

import json
import subprocess
from pathlib import Path
from threading import Event, Thread
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "grafana/k6:0.57.0"
NETWORK = "shiji_default"
TIERS = (50, 150, 500)
WARM = """
import sys
from urllib.parse import urlencode
from urllib.request import Request, urlopen

for query in ({"category":"electronics","sort":"recent"}, {"category":"books","sort":"recent"},
              {"q":"耳机"}, {"page":2, "sort":"recent"}):
    request = Request(
        "http://127.0.0.1:8000/api/v1/listings/?" + urlencode(query),
        headers={"X-Shiji-Bench-Run": sys.argv[1]},
    )
    with urlopen(request, timeout=5) as response:
        assert response.headers.get("X-Shiji-Cache") == "miss", "Cache isolation could not be observed"
        assert response.headers.get("X-Shiji-Catalog-Queries") is not None, "Demo benchmark mode is required"
        response.read()
"""


def save(path, result):
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def resources(stop, samples):
    for wait in (15, 20, 20):
        if stop.wait(wait):
            return
        try:
            result = subprocess.run(
                ["docker", "stats", "--no-stream", "--format", "{{json .}}", "shiji-web-1", "shiji-db-1"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=True,
                timeout=12,
            )
            rows = [json.loads(line) for line in result.stdout.splitlines()]
            samples.append([{key: row[key] for key in ("Name", "CPUPerc", "MemUsage")} for row in rows])
        except (subprocess.SubprocessError, KeyError, ValueError):
            samples.append(None)


def run_tier(vus, source, folder):
    token = uuid4().hex
    subprocess.run(
        ["docker", "compose", "exec", "-T", "web", "python", "-c", WARM, token],
        cwd=ROOT,
        check=True,
        timeout=30,
    )
    stop, samples = Event(), []
    sampler = Thread(target=resources, args=(stop, samples))
    sampler.start()
    try:
        process = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "-i",
                "--network",
                NETWORK,
                "-e",
                "BASE_URL=http://web:8000",
                "-e",
                f"BENCH_RUN={token}",
                "-e",
                f"VUS={vus}",
                "-e",
                "DURATION=60s",
                IMAGE,
                "run",
                "--quiet",
                "-",
            ],
            cwd=ROOT,
            input=source,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            check=True,
            timeout=120,
        )
    finally:
        stop.set()
        sampler.join()
    rows = (line for line in process.stdout.splitlines() if line.startswith('{"requests":'))
    payload = json.loads(next(rows))
    expected = {"requests", "rps", "p50_ms", "p95_ms", "p99_ms", "failure_rate", "vus_max"}
    if set(payload) != expected or payload["requests"] <= 0 or payload["vus_max"] != vus:
        raise RuntimeError(f"incomplete k6 result for {vus} VU")
    save(folder / f"k6-read-{vus}.json", payload)
    print(f"{vus} VU: " + json.dumps(payload), flush=True)
    return {"vus": vus, "bench_run": token, "samples": samples}


def main():
    subprocess.run(["docker", "network", "inspect", "--format", "{{.Name}}", NETWORK], check=True, timeout=10)
    source = (ROOT / "ops" / "k6" / "catalog.js").read_text(encoding="utf-8-sig")
    folder = ROOT / "bench-results"
    evidence = [run_tier(vus, source, folder) for vus in TIERS]
    save(folder / "k6-resource-samples.json", evidence)


if __name__ == "__main__":
    main()
