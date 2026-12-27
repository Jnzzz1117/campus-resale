# Phase 3.2 · Prometheus、Grafana 与告警

## 启动和查证

Prometheus 在容器网络抓取 `web:8000/metrics/` 和 `worker:9101`。Worker 主进程提供 HTTP 采集端点，任务子进程通过共享指标目录更新计数、直方图和业务状态。演示配置显式允许 Compose 的 `web` 主机名，解决实测抓取返回 `400` 的问题。

```powershell
docker compose --profile model --profile observability up -d --wait --wait-timeout 120
docker compose --profile observability exec -T prometheus promtool check rules /etc/prometheus/alerts.yml
docker compose exec -T web python manage.py shell -c "from market.tasks import reconcile_ledger_task; print(reconcile_ledger_task.delay().id)"
curl.exe -fsS http://127.0.0.1:9090/-/healthy
curl.exe -fsS http://127.0.0.1:9090/api/v1/targets
curl.exe -fsS http://127.0.0.1:9090/api/v1/rules
curl.exe -fsS http://127.0.0.1:9090/api/v1/alerts
curl.exe -fsS http://127.0.0.1:3000/api/health
curl.exe -fsS http://127.0.0.1:3000/api/dashboards/uid/shiji-overview
curl.exe -fsS http://127.0.0.1:8096/metrics/
docker compose -f compose.yml -f compose.prod.yml --profile model --profile observability up -d --build --wait --wait-timeout 140
```

## 实际输出

```text
Prometheus /-/healthy: Prometheus Server is Healthy.
Prometheus targets: {"shiji-web": "up", "shiji-worker": "up"}
Celery reconcile: {"ok": "1", "success_counter": "1"}
Prometheus rules: {"shiji-operations": ["ShijiOutboxBacklog", "ShijiOutboxDeadLetters", "ShijiReconcileFailed", "ShijiHighHttp5xx", "ShijiReconcileStale"]}
Prometheus active alerts: 0
Grafana health: {"database": "ok", "version": "11.6.0"}
Grafana dashboard: {"uid": "shiji-overview", "title": "拾集 可观测性总览", "panels": 10}
Demo metric families: shiji_catalog_cache_total, shiji_http_request_duration_seconds, shiji_http_requests_total, shiji_ledger_journals_total, shiji_outbox_backlog, shiji_outbox_dead_letters, shiji_outbox_published_total, shiji_payment_events_total, shiji_reconcile_last_run_timestamp_seconds, shiji_reconcile_ok
Production health HTTP 200 {"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
Production ingress /metrics/: HTTP 404
Production published ports: nginx 8088, 8443
Production targets: shiji-web=up, shiji-worker=up
```

## 限制

Grafana 在演示环境仅允许本机匿名 Viewer。生产覆盖层不发布 Grafana、Prometheus 或 Worker 采集端口，仅在内部网络抓取。规则已被解析和加载，本轮未制造死信或损坏账本来触发告警，也未配置外部通知。

排查见[运行手册](runbook.md#监控与告警)，选型见 [ADR 0005](adr/0005-observability-stack.md)。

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
SQLite: Ran 101 tests in 8.467s / OK
Docker MySQL: Ran 101 tests in 11.968s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```
