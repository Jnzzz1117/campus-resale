# 1.6 文档与最终验收

README 顶部加入项目定位、功能、架构概览、CI 徽章占位和文档索引。新增架构文档与 ADR 0001–0003。页面内 Mermaid 通过语法解析，Markdown 相对链接检查通过；GitHub 托管渲染未测。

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
SQLite: Ran 50 tests in 4.987s / OK
Docker MySQL: Ran 50 tests in 9.304s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```

## 最终实测

```text
README.md: flowchart-v2
docs/architecture.md: flowchart-v2
docs/architecture.md: flowchart-v2
docs/architecture.md: stateDiagram
docs/architecture.md: er
docs/architecture.md: sequence
Mermaid syntax: 6 passed; local documentation links: 39 passed
TOTAL 2072 206 90.06%
Production: {"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```

## Phase 1 全部文件

```text
A	.gitattributes
A	.github/workflows/ci.yml
M	.gitignore
A	.pre-commit-config.yaml
A	Makefile
M	README.md
M	campus_market/asgi.py
M	campus_market/settings.py
A	compose.prod.yml
A	docs/adr/0001-mysql-redis-celery-channels.md
A	docs/adr/0002-versioned-catalog-cache.md
A	docs/adr/0003-local-model-and-rule-fallback.md
A	docs/architecture.md
A	docs/phase-1-1-toolchain.md
A	docs/phase-1-2-coverage.md
A	docs/phase-1-3-ci.md
A	docs/phase-1-4-production.md
A	docs/phase-1-5-backup.md
A	docs/phase-1-6-documentation.md
A	docs/phase-1-design.md
A	docs/runbook.md
M	market/api.py
M	market/api_serializers.py
M	market/forms.py
M	market/live.py
M	market/management/commands/eval_sell_agent.py
M	market/management/commands/seed_demo.py
M	market/migrations/0001_initial.py
M	market/migrations/0002_sellingdraft.py
M	market/migrations/0003_remove_order_one_active_order_per_listing_and_more.py
M	market/models.py
M	market/pricing.py
M	market/sell_agent.py
M	market/sell_forms.py
M	market/sell_model.py
M	market/sell_views.py
M	market/services.py
M	market/tasks.py
A	market/test_quality.py
M	market/test_runner.py
M	market/test_selling.py
M	market/test_upgrades.py
M	market/tests.py
M	market/throttles.py
M	market/views.py
A	ops/backup_mysql.sh
M	ops/bench_catalog.py
M	ops/eval_pricing.py
M	ops/init_env.py
A	ops/init_prod_env.py
M	ops/migrate_legacy.py
A	ops/nginx.conf
A	ops/restore_mysql.sh
A	ops/smoke_prod.py
M	ops/start_full.py
M	ops/web.sh
A	pyproject.toml
A	requirements-dev.txt
M	requirements.txt
M	run_demo.py
M	run_model.py
```
