# 2.5 接口、页面和真实交易演示

Vue 订单详情与经典模板显示支付状态、演示支付与退款提示。卖家未收款时不能确认交接。钱包按会话返回最近分录，接口授权和经典支付入口纳入回归。

```powershell
cd frontend
npm ci
npm run build
cd ..
docker compose exec -T web python manage.py migrate
docker compose exec -T web python manage.py seed_demo
docker compose exec -T web python manage.py backfill_legacy_settlements
.\.venv\Scripts\python.exe ops/demo_escrow.py --run
docker compose exec -T web python -m ops.eval_pricing
docker compose -f compose.yml -f compose.prod.yml --profile model up -d --build --wait
```

Node 安装 58 个包。Vite 转换 1,627 个模块，构建耗时 4.61 秒。命令结束时无待应用迁移，第二次历史补记为 0。真实 API 操作完成订单 48 放款、订单 49 自动退款，两次严格对账均返回成功。放款后托管为 0.00，卖家钱包新增 121.60，平台手续费余额为 222.40。退款后托管为 0.00，钱包保持 4,225.60。最终 48 笔支付、96 张凭证，退款 1 笔。定价九条查询的整组矩阵与 Phase 1 一致，默认耳机检索 5 条、128.00 元。

生产环境使用从本机容器读取的公开证书作为本次烟测的信任来源。HTTPS 健康与静态/媒体成功，WebSocket 返回 101 并收到另一个 Django 进程发出的订单事件。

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
SQLite: Ran 85 tests in 7.425s / OK
Docker MySQL: Ran 85 tests in 11.494s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```

## 演示与生产原始摘要

```text
{"flow": "release", "order": 48, "payment": "released", "wallet": "4225.60", "wallet_delta": "121.60", "reconciliation": {"payments": 47, "journals": 94, "paid_count": 47, "released_count": 47, "refund_count": 0, "escrow": "0.00", "revenue": "222.40", "gateway_clearing": "4448.00", "wallets": {"user:1:wallet": "4225.60"}}}
{"flow": "refund", "order": 49, "payment": "refunded", "wallet": "4225.60", "reconciliation": {"payments": 48, "journals": 96, "paid_count": 48, "released_count": 47, "refund_count": 1, "escrow": "0.00", "revenue": "222.40", "gateway_clearing": "4448.00", "wallets": {"user:1:wallet": "4225.60"}}}
HTTP 301 Location: https://127.0.0.1:8443/api/v1/health/
HTTPS 200 health: {"status": "ok", "database": "mysql", "cache": "redis", "realtime": "websocket"}
Security headers: Content-Security-Policy, Strict-Transport-Security, X-Content-Type-Options, Referrer-Policy, X-Frame-Options
SPA 200; built JavaScript 200 with gzip; catalog image 200
Media 200 image/jpeg
WebSocket 101; ready; pong; order_changed from separate Django process
```
