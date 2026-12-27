# 1.5 备份恢复验收

两个脚本的 `sh -n` 检查均退出 0。备份标识 `shiji-20261227T072008Z-9BNgHd`，演练目标库 `shiji_restore_a8666fd04b`，源数据为合成样例。两次恢复都通过 SHA-256 与六张关键表行数核对。改坏的值 `phase1-backup-damaged` 恢复为 `phase1-backup-original`，商品 ID 和状态一致。命令、逐表数据与注意事项见 [备份恢复手册](runbook.md)。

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
SQLite: Ran 50 tests in 5.132s / OK
Docker MySQL: Ran 50 tests in 6.530s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```
