# 1.2 覆盖率验收

```powershell
python -m coverage run --source=market,campus_market manage.py test market
python -m coverage report -m
```

| 测试 | 运行语句 | 总语句 | 行覆盖率 |
|---|---:|---:|---:|
| 原有 43 项 | 1,676 | 1,964 | 85.34% |
| 增至 50 项 | 1,863 | 2,065 | 90.22% |

原始报告基线为 `TOTAL 1964 288`，更新后为 `TOTAL 2065 202 90.22%`，覆盖率采集的 50 项测试耗时 6.289 秒。统计加入两个包发现的全部源码和测试文件，无排除项。coverage 配置规定 85% 门槛。

新增回归覆盖 WebSocket 参与者通知、匿名/无权限/错误来源拒绝、模型图文请求与响应校验、模型健康故障、Redis 健康降级和草稿刷新/越权发布/重放。测试使用模型响应替身。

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
SQLite: Ran 50 tests in 5.135s / OK
Docker MySQL: Ran 50 tests in 6.870s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```
