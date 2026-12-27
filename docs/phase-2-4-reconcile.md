# 2.4 对账验收

八项对账校验覆盖凭证借贷、账户余额、托管、通道清算、费用、钱包、订单支付一致性和日指标。六项回归验证干净数据，以及异常分录、余额、退款凭证和支付状态。每日 03:00 的对账任务遇到失败写 ERROR。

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
SQLite: Ran 83 tests in 7.562s / OK
Docker MySQL: Ran 83 tests in 11.984s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```

```text
journal_balanced: PASS
account_balance: PASS
escrow_liability: PASS
gateway_clearing: PASS
revenue_fees: PASS
wallet_balances: PASS
order_payment_consistency: PASS
daily_metrics: PASS
{"payments": 46, "journals": 92, "paid_count": 46, "released_count": 46, "refund_count": 0, "escrow": "0.00", "revenue": "216.00", "gateway_clearing": "4320.00", "wallets": {"user:1:wallet": "4104.00"}}
```
