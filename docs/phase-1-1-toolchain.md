# 1.1 开发工具链验收

本机安装 `requirements-dev.txt`，开发包位于 Git 忽略目录。实际版本为 Ruff 0.17.8、Coverage.py 7.18.1、mypy 1.20.2、pre-commit 4.7.0。

```powershell
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m ruff format --check .
python -m pre_commit validate-config
python -m pre_commit run --all-files
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test market
docker compose --profile model up -d --build --wait --wait-timeout 120
curl.exe -fsS http://127.0.0.1:8096/api/v1/health/
docker compose exec -T web python manage.py test market --verbosity 2
```

```text
All checks passed!
54 files already formatted
Ruff lint ........................................................... Passed
Ruff format verification ............................................ Passed
System check identified no issues (0 silenced).
SQLite: Ran 43 tests in 2.316s / OK
Docker MySQL: Creating test database for alias 'default' ('test_shiji')...
Docker MySQL: Ran 43 tests in 3.269s / OK
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```

Compose 退出码为 0。ASGI 文件的一处 E402 抑制有注释，路由引用模型，因此必须等 Django 应用注册完成。Makefile 封装相同命令。本机找不到 GNU Make，Make 本身未测。mypy 版本已检查，类型检查尚未配置为门禁。
