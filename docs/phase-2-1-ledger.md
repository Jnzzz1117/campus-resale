# 2.1 复式账本验收

新增三张账本表和 `0004_double_entry_ledger` 迁移，原订单流程保持兼容。新增借贷平衡、手续费舍入、余额方向、重放、透支和非法金额用例。复式记账需业务事务，逐科目加锁；负余额或未平分录会拒绝写入。

```powershell
python manage.py makemigrations market --name double_entry_ledger
python ops/ci_status.py --sha e8812ab
```

迁移生成成功。CI 查询命令对阶段基线返回 `completed, success`，`frontend`、`test-sqlite`、`test-mysql`、`lint`、`docker` 均为 `success`。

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
SQLite: Ran 55 tests in 5.120s / OK
Docker MySQL: Ran 55 tests in 6.388s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```
