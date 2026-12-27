# Phase 3.4 · 文档与最终验收

## 本轮交付

README 汇总监控和压测方法，[架构文档](architecture.md#可观测性数据流)标示采集链路，[简历与面试](../简历与面试.md)补充指标与容量证据。

- 3.1 [指标与结构化日志](phase-3-1-observability.md) · [五项 CI 通过](https://github.com/Jnzzz1117/campus-resale/actions/runs/52089880250)
- 3.2 [监控与告警](phase-3-2-monitoring.md) · [五项 CI 通过](https://github.com/Jnzzz1117/campus-resale/actions/runs/52090999887)
- 3.3 [规模压测](phase-3-3-loadtest.md) · [五项 CI 通过](https://github.com/Jnzzz1117/campus-resale/actions/runs/52092305585)

## 最终验收补充命令

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m coverage run manage.py test market
.\.venv\Scripts\python.exe -m coverage report
docker compose exec -T web python manage.py reconcile_ledger --strict
curl.exe -fsS http://127.0.0.1:9090/-/healthy
curl.exe -fsS http://127.0.0.1:9090/api/v1/targets
curl.exe -fsS http://127.0.0.1:9090/api/v1/rules
curl.exe -fsS http://127.0.0.1:9090/api/v1/alerts
curl.exe -fsS http://127.0.0.1:3000/api/health
curl.exe -fsS "http://127.0.0.1:3000/api/search?query=%E6%8B%BE%E9%9B%86"
curl.exe -fsS http://127.0.0.1:8096/metrics/ | Select-String "shiji_" | Select-Object -First 15
curl.exe -fsSI http://127.0.0.1:8096/static/market/products.png
docker compose -f compose.yml -f compose.prod.yml up -d --build --wait
curl.exe -kfsS https://127.0.0.1:8443/api/v1/health/
Push-Location frontend
npm.cmd ci
npm.cmd run build
Pop-Location
```

Vite 提示 `/static/market/products.png` 交给运行时解析。演示服务实测该路径返回 HTTP 200，类型为 `image/png`。生产健康检查另使用 Nginx 容器导出的公开证书校验 TLS，`/metrics/` 在 HTTPS 入口返回 `404`。

```text
Ruff: All checks passed!
TOTAL                                                                           3566    276  92.26%
journal_balanced: PASS
account_balance: PASS
escrow_liability: PASS
gateway_clearing: PASS
revenue_fees: PASS
wallet_balances: PASS
order_payment_consistency: PASS
daily_metrics: PASS
{"payments": 48, "journals": 96, "paid_count": 48, "released_count": 47, "refund_count": 1, "escrow": "0.00", "revenue": "222.40", "gateway_clearing": "4448.00", "wallets": {"user:1:wallet": "4225.60"}}
Prometheus Server is Healthy.
Prometheus shiji-web: up (http://web:8000/metrics/)
Prometheus shiji-worker: up (http://worker:9101/metrics)
Rule group shiji-operations: 5 rules
Active alerts: 0
Grafana database: ok
Grafana dashboard: shiji-overview
Production health HTTP 200 {"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
Production ingress /metrics/: HTTP 404
added 58 packages in 1m
../static/spa/assets/index-DvUcoRFJ.js   341.61 kB │ gzip: 121.56 kB
✓ built in 4.72s
First 15 metrics lines:

# HELP shiji_catalog_cache_total Catalog cache results
# TYPE shiji_catalog_cache_total counter
shiji_catalog_cache_total{result="hit"} 0.0
shiji_catalog_cache_total{result="miss"} 0.0
shiji_catalog_cache_total{result="bypass"} 0.0
shiji_catalog_cache_total{result="unavailable"} 0.0
# HELP shiji_payment_events_total Mock payment callback results
# TYPE shiji_payment_events_total counter
shiji_payment_events_total{outcome="held"} 0.0
shiji_payment_events_total{outcome="refunded"} 0.0
shiji_payment_events_total{outcome="duplicate"} 0.0
shiji_payment_events_total{outcome="ignored"} 0.0
shiji_payment_events_total{outcome="rejected"} 0.0
# HELP shiji_ledger_journals_total Committed accounting journals
# TYPE shiji_ledger_journals_total counter

Static asset check:
HTTP/1.1 200 OK
Content-Type: image/png
```

文档校验：Mermaid syntax: 9 passed, local documentation links: 81 passed

单机压测的范围与已知限制见[报告](phase-3-3-loadtest.md#读压测)。最终提交在 `git push origin main` 之后使用 `.\.venv\Scripts\python.exe ops\ci_status.py --wait` 核验。最终 Main 与标签的 CI 链接留在 [v0.3.0 Release](https://github.com/Jnzzz1117/campus-resale/releases/tag/v0.3.0)。

## 演示回归

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test market
docker compose --profile model --profile observability up -d --build --wait --wait-timeout 120
curl.exe -fsS http://127.0.0.1:8096/api/v1/health/
docker compose exec -T web python manage.py test market --verbosity 2
```

```text
System check identified no issues (0 silenced).
SQLite: Ran 104 tests in 8.541s / OK
Docker MySQL: Ran 104 tests in 12.012s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```
