# 3.1 指标与结构化日志验收

固定依赖 `prometheus-client==0.27.0`。新增 13 项测试，覆盖请求号、受限标签、指标端点开关与令牌、JSON 日志、缓存及业务计数。SQLite 使用默认注册表，容器 Web 使用专用多进程目录。账本、支付和成功投递在事务提交后计数。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -r requirements.txt
.\.venv\Scripts\python.exe -m ruff check .
curl.exe -fsS http://127.0.0.1:8096/metrics/ | Select-String '^# TYPE shiji_'
docker compose -f compose.yml -f compose.prod.yml --profile model up -d --build --wait --wait-timeout 140
docker compose -f compose.yml -f compose.prod.yml exec -T web python -m ops.metrics_probe
```

```text
shiji_http_requests_total                          counter
shiji_http_request_duration_seconds                histogram
shiji_catalog_cache_total                         counter
shiji_payment_events_total                        counter
shiji_ledger_journals_total                        counter
shiji_outbox_published_total                      counter
shiji_outbox_backlog                              gauge
shiji_outbox_dead_letters                         gauge
shiji_reconcile_ok                                gauge
shiji_reconcile_last_run_timestamp_seconds        gauge
Production health HTTP 200 {"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
Production ingress /metrics/: HTTP 404
Workers: PID 10 served 13 requests; PID 11 served 11 requests
Aggregated request counter: before 0, after 24, delta 24
```

生产统计由内部 Web 端点读取，通过相同请求 ID 在访问日志中逐条核对进程分配。HTTPS 探测使用容器公开证书校验。多进程数据随容器启动清理，不作为业务历史保存。生产 Nginx 封闭指标路由；可选 Bearer 校验适用于内部抓取。

## 演示回归

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test market
docker compose --profile model up -d --build --wait --wait-timeout 120
curl.exe -fsS http://127.0.0.1:8096/api/v1/health/
docker compose exec -T web python manage.py test market --verbosity 2
```

```text
System check identified no issues (0 silenced).
SQLite: Ran 98 tests in 8.890s / OK
Docker MySQL: Ran 98 tests in 12.663s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```
