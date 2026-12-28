# Phase 5.1 · 架构总图与链接检查

以 `5806691` / `v0.4.1` 为底，`git pull --ff-only` 返回 `Already up to date.`，工作区起始干净。新总图替换原「容器拓扑」图，其余七张子图保留。组件速查表有 17 行。作品集的单页架构提炼了交易、异步、AI 和观测的取舍。

## Compose 与实际链路

```powershell
docker compose --profile model --profile observability config --services
docker compose -f compose.yml -f compose.prod.yml --profile model --profile observability config --services
```

```text
演示 9 服务
db
redis
web
embed
model
prometheus
worker
beat
grafana

生产 11 服务，长驻 10
prometheus
grafana
model
db
redis
web
worker
beat
certificate
nginx
embed
```

`ops/web.sh` 确认演示用 Daphne，生产用 Uvicorn 两个工作进程。Nginx 的 SSE 精确匹配路由上关闭了缓冲，生产外部 `/metrics/` 返回 404。Worker 的 `relay_outbox` 调用 `relay_once`，过期关单走 `expire_reservations`，账本由定时任务校验。生产的监控服务在 Compose 私网，演示监控端口绑定本机。

```powershell
curl.exe -fsS http://127.0.0.1:8096/metrics/ | Select-String '^# TYPE shiji_'
curl.exe -fsS http://127.0.0.1:9090/api/v1/targets
curl.exe -fsS http://127.0.0.1:9090/api/v1/rules
(Get-Content ops/grafana/dashboards/shiji-overview.json -Raw | ConvertFrom-Json).panels.Count
```

```text
http://web:8000/metrics/ up
http://worker:9101/metrics up
Web shiji 指标：18 族
Worker shiji 指标：18 族（按其 /metrics 端点在运行中实际返回的 # TYPE 统计）
Prometheus 加载 5 条告警
Grafana 总览 13 个面板
```

附件里 Worker 的 2 族线索与当前端点不符，图中保留实际端点和采集关系。报警规则已加载，未制造故障触发通知。

## SVG 与相对链接

```powershell
.\.venv\Scripts\python.exe ops\build_architecture_svg.py
.\.venv\Scripts\python.exe ops\build_architecture_svg.py --check
.\.venv\Scripts\python.exe ops\check_docs_links.py
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```

```text
wrote architecture SVG (15636 bytes)
architecture SVG matches (15636 bytes)
{http://www.w3.org/2000/svg}svg 0 0 1600 1000 161
rect: 32 text: 68 arrows: 17 bytes: 15636
外链、@import、script、image 检查：无命中
原文档：checked 132 links in 41 files, 0 broken
checked 177 links in 44 files, 0 broken
All checks passed!
137 files already formatted
```

已逐条核对 SVG 文字。新增链接在编写中曾指向错误的缓存 ADR 路径，已改为 `0002-versioned-catalog-cache.md`。历史文档没有已知坏链。检测器以相对文件为单位，跳过代码围栏、外链和锚点。SVG 的字体取自本机字体栈。

## 本项改动统计

```text
 docs/architecture.md            |  59 ++++++---
 docs/portfolio/architecture.md  |  27 ++++
 docs/portfolio/architecture.svg | 178 ++++++++++++++++++++++++++
 docs/portfolio/facts.md         |  18 +++
 ops/build_architecture_svg.py   | 269 ++++++++++++++++++++++++++++++++++++++++
 ops/check_docs_links.py         |  67 ++++++++++
 6 files changed, 604 insertions(+), 14 deletions(-)
```
