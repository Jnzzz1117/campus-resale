import http from "k6/http";

const base = __ENV.BASE_URL || "http://web:8000";
const benchmark = __ENV.BENCH_RUN;
if (base !== "http://web:8000" || !/^[0-9a-f]{32}$/.test(benchmark || "")) {
  throw new Error("Expected the local Compose origin and an isolated 32-hex benchmark run id.");
}
const queries = [
  "category=electronics&sort=recent", "category=books&sort=recent",
  "q=" + encodeURIComponent("耳机"), "page=2&sort=recent",
];
const params = {
  headers: { Host: "127.0.0.1", "X-Shiji-Bench-Run": benchmark },
  timeout: "10s",
};

export const options = {
  scenarios: { catalog_read: { executor: "constant-vus", vus: Number(__ENV.VUS), duration: __ENV.DURATION || "60s", gracefulStop: "10s" } },
  discardResponseBodies: true,
  summaryTrendStats: ["med", "p(95)", "p(99)"],
};

export default function () {
  http.get(base + "/api/v1/listings/?" + queries[(__VU - 1) % queries.length], { ...params, tags: { name: "catalog" } });
  if (Math.random() < 0.1) {
    http.get(base + "/api/v1/health/", { ...params, tags: { name: "health" } });
  }
}

export function handleSummary(data) {
  const metric = data.metrics;
  const latency = metric.http_req_duration.values;
  return { stdout: JSON.stringify({
    requests: metric.http_reqs.values.count,
    rps: metric.http_reqs.values.rate,
    p50_ms: latency.med,
    p95_ms: latency["p(95)"],
    p99_ms: latency["p(99)"],
    failure_rate: metric.http_req_failed.values.rate,
    vus_max: metric.vus_max.values.max,
  }) + "\n" };
}
