# 2.6 Phase 2 最终验收

本机最终覆盖率 91.45%（2,876/3,145），覆盖率运行 85 项测试、耗时 10.455 秒。85% 的 CI 门槛保持，达到 Phase 2 的 88% 目标。Ruff 检查通过，93 个文件格式符合要求。Mermaid 解析通过 8 张图，55 个相对链接有效。

```powershell
.\.venv\Scripts\python.exe -m coverage run manage.py test market
.\.venv\Scripts\python.exe -m coverage report
docker compose exec -T web python manage.py reconcile_ledger --json --strict
.\.venv\Scripts\python.exe ops/demo_escrow.py --run
docker compose exec -T web python -m ops.eval_pricing
```

真实演示已在 [2.5 证据](phase-2-5-interfaces.md) 执行，两笔订单未为文档验收重复创建。最终八项严格对账全部通过，托管 0.00 元、收入 222.40 元、演示卖家余额 4,225.60 元、清算余额 4,448.00 元。共有 48 笔支付和 96 张凭证。见 [机器可读对账结果](phase-2-reconcile.json)。

逐项推送后五个任务均成功：[2.1](https://github.com/Jnzzz1117/campus-resale/actions/runs/52079548858)、[2.2](https://github.com/Jnzzz1117/campus-resale/actions/runs/52080303124)、[2.3](https://github.com/Jnzzz1117/campus-resale/actions/runs/52080703118)、[2.4](https://github.com/Jnzzz1117/campus-resale/actions/runs/52081164054)、[2.5](https://github.com/Jnzzz1117/campus-resale/actions/runs/52085067414)。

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
SQLite: Ran 85 tests in 8.600s / OK
Docker MySQL: Ran 85 tests in 13.521s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```
