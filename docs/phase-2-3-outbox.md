# 2.3 事务性 Outbox 验收

`0006_outbox_consumer_delivery` 增加消费者投递记录。`relay_outbox` 每 5 秒触发。新增 7 项回归，实测事务回滚、重复入队、WebSocket 订单组通知、指标不重算、异常恢复和 5 次失败进入死信。`process_outbox` 的回归实测输出 `Published: 2; retryable failures: 0; dead letters: 0`。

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
SQLite: Ran 77 tests in 6.736s / OK
Docker MySQL: Ran 77 tests in 10.511s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```
