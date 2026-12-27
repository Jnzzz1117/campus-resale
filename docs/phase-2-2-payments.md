# 2.2 模拟担保支付验收

模拟通道验证 HMAC 签名后处理原始回调。新增 15 项用例，包括买家身份、重复发起、签名拒绝、重复回调、错金额、迟到退款、放款、取消和超时。原确认与取消并发用例增加支付状态和两张凭证检查。

迁移 0005 增加 Payment、WebhookEvent、OutboxEvent 和 DailyMetrics。生产启动脚本可在保留现有口令的前提下初始化随机签名密钥。历史数据的补记使用管理命令，迁移本身不修改旧订单。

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
SQLite: Ran 70 tests in 6.589s / OK
Docker MySQL: Ran 70 tests in 9.858s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```
