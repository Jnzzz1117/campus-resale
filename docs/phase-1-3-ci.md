# 1.3 CI 验收

本机解析 `.github/workflows/ci.yml` 得到 `lint, test-sqlite, test-mysql, frontend, docker` 五个任务。GitHub 托管任务未测，当前本地仓库没有远程。以下为本机等价命令和真实输出。

```text
python -m ruff check .                 All checks passed!
python -m coverage run manage.py test market
python -m coverage xml                 ci-coverage.xml 已生成
python -m coverage report              TOTAL 2065 202 90.22%
Node                                   v22.23.4
npm ci                                 added 58 packages in 24s
npm run build                          1626 modules transformed; built in 4.84s
docker build --tag shiji-phase1-ci:local .  exit 0
```

Vite 保留了 `/static/market/products.png` 的运行时路径，由 Django 静态目录提供。MySQL 任务在独立 8.4 服务授权 `test_shiji`，使用基础 Compose 对应的数据库环境变量；本机实测见下方。各任务没有下载模型权重。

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
SQLite: Ran 50 tests in 5.181s / OK
Docker MySQL: Ran 50 tests in 6.052s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```
