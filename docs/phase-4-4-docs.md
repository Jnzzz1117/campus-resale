# Phase 4.4 · 文档、面板与最终验收

## 交付与检查记录

- [4.1 向量定价、A/B 与断线恢复](phase-4-1-embedding-pricing.md) · [五项 CI 通过](https://github.com/Jnzzz1117/campus-resale/actions/runs/52124305728)
- [4.2 SSE 逐帧到达及生产配置隔离演练](phase-4-2-sse-streaming.md) · [五项 CI 通过](https://github.com/Jnzzz1117/campus-resale/actions/runs/52125545775)
- [4.3 五个只读工具、修订与真实模型评测](phase-4-3-tools-multiturn.md) · [五项 CI 通过](https://github.com/Jnzzz1117/campus-resale/actions/runs/52127513445)

新增三张 AI 面板并通过 Grafana API 验证，面板总数 13。两个 Prometheus 目标仍为 Web 和 Worker。假报价、后续上下文漏改、五工具版本的完成率退化，以及一次正常降级的 SSE 结果随仓库留档。

## 最终验收补充命令

```powershell
.\.venv\Scripts\python.exe -m coverage run manage.py test market
.\.venv\Scripts\python.exe -m coverage report
.\.venv\Scripts\python.exe -m ruff check .
docker compose exec -T embed /app/llama-server --version
docker compose exec -T web python manage.py reconcile_ledger --strict
docker compose exec -T web python manage.py eval_pricing_recall --json
docker compose exec -T web python manage.py eval_sell_agent --json
docker compose exec -T web python manage.py eval_sell_agent_multiturn --json
docker compose exec -T web python ops/sse_probe.py --base-url http://127.0.0.1:8000
curl.exe -fsS 'http://127.0.0.1:8096/api/v1/pricing/?title=%E5%A4%B4%E6%88%B4%E5%BC%8F%E8%93%9D%E7%89%99%E8%80%B3%E6%9C%BA&category=electronics&condition=good&sample=demo'
curl.exe -fsS http://127.0.0.1:8096/metrics/ | Select-String 'shiji_(embedding|pricing_recalls|sell_)'
curl.exe -fsS http://127.0.0.1:9090/api/v1/targets
curl.exe -fsS 'http://127.0.0.1:3000/api/search?query=%E6%8B%BE%E9%9B%86'
.\.venv\Scripts\python.exe -m json.tool ops/grafana/dashboards/shiji-overview.json
Push-Location frontend
npm.cmd run build
node --test tests/sse.test.mjs
Pop-Location
docker compose -f compose.yml -f compose.prod.yml --profile model --profile observability up -d --build --wait
curl.exe -kfsS https://127.0.0.1:8443/api/v1/health/
.\.venv\Scripts\python.exe ops/sse_probe.py --base-url https://127.0.0.1:8443 --username phase4-sse-proof --ca-file <证书路径> --curl --min-gap-ms 20
```

在 Web 容器内 POST 三个字符串到 `http://embed:8098/v1/embeddings`，记录返回维度与数量。TLS SSE 由宿主连接真实的 8443 端口。Web 容器自身的 `127.0.0.1` 不指向宿主 Nginx。探针在隔离的生产配置与临时 SQLite 中完成，原生产入口随后恢复。

```text
Ruff: All checks passed!
TOTAL                                                                           4546    333  92.67%
Model: version: 1.2.0-dev (build 13719, commit 525dba565)
Embedding response: {"http": 200, "model": "bge-small-zh-v1.5", "records": 3, "dimension": 512}
Pricing: hybrid, 5 matched sales, 128.00
journal_balanced: PASS
account_balance: PASS
escrow_liability: PASS
gateway_clearing: PASS
revenue_fees: PASS
wallet_balances: PASS
order_payment_consistency: PASS
daily_metrics: PASS
Prometheus shiji-web: up
Prometheus shiji-worker: up
Grafana: 拾集 可观测性总览, 13 panels
# TYPE shiji_embedding_duration_seconds histogram
# TYPE shiji_sell_draft_duration_seconds histogram
# TYPE shiji_sell_draft_runs_total counter
# TYPE shiji_sell_tool_calls_total counter
# TYPE shiji_sell_revisions_total counter
# TYPE shiji_embedding_requests_total counter
# TYPE shiji_embedding_cache_total counter
# TYPE shiji_pricing_recalls_total counter
Production health HTTP 200 {"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
Production ingress /metrics/: HTTP 404
Production unauthenticated draft stream: HTTP 403 application/json
# tests 5
# pass 5
# fail 0
✓ built in 4.70s

Demo SSE, final build:
HTTP 200 content-type=text/event-stream; charset=utf-8
t=4378.48ms gap=4378.48ms stage {"stage": "extract", "status": "done", "engine": "model", "ms": 4360, "detail": "由本地视觉模型整理商品字段，等待卖家核对。"}
t=6134.44ms gap=1755.96ms tool {"name": "check_policy", "label": "发布规则检查", "ok": true, "ms": 0, "detail": "通过基础关键词检查。"}
t=6810.55ms gap=676.12ms tool {"name": "search_similar_sales", "label": "检索相似成交", "ok": true, "ms": 21, "detail": "匹配 5 笔成交。"}
t=8735.51ms gap=1924.96ms tool {"name": "list_active_competition", "label": "同类在售概况", "ok": true, "ms": 2, "detail": "暂无其他卖家同类在售商品。"}
t=11720.27ms gap=2984.76ms draft {"id": 209, "engine": "fallback", "next": "/sell/209/"}
t=11720.57ms gap=0.31ms done {"ok": true, "total_ms": 11703}

Isolated Nginx on 8443, final build:
HTTP/1.1 200 OK
t=1514.46ms gap=1514.46ms stage {"stage": "extract", "status": "done", "engine": "model", "ms": 1446, "detail": "由本地视觉模型整理商品字段，等待卖家核对。"}
t=1888.51ms gap=374.05ms tool {"name": "check_policy", "label": "发布规则检查", "ok": true, "ms": 0, "detail": "通过基础关键词检查。"}
t=2318.51ms gap=430.01ms tool {"name": "search_similar_sales", "label": "检索相似成交", "ok": true, "ms": 4, "detail": "匹配 0 笔成交。"}
t=2764.03ms gap=445.52ms tool {"name": "list_active_competition", "label": "同类在售概况", "ok": true, "ms": 2, "detail": "暂无其他卖家同类在售商品。"}
t=5332.09ms gap=2568.06ms draft {"id": 1, "engine": "fallback", "next": "/sell/1/"}
t=5332.22ms gap=0.13ms done {"ok": true, "total_ms": 5265}
```

[语义标注、三模式及回退](pricing-recall-eval.md) · [旧样例复测 JSON](sell-agent-phase4-regression.json) · [多轮修订结果](sell-agent-multiturn-eval.md)。三组模型评测按对应阶段命令执行。最终生产构建与演示构建继续用同一应用代码。

文档检查结果为 Mermaid syntax: 10 passed, local documentation links: 100 passed。推送后运行 `.\.venv\Scripts\python.exe ops\ci_status.py --wait`。最终 main 和标签运行链接见 [v0.4.0 Release](https://github.com/Jnzzz1117/campus-resale/releases/tag/v0.4.0)。

## 演示回归

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test market
docker compose --profile model --profile observability up -d --build --wait --wait-timeout 120
curl.exe -fsS http://127.0.0.1:8096/api/v1/health/
docker compose exec -T web python manage.py test market --verbosity 2
```

```text
System check identified no issues (0 silenced).
SQLite: Ran 140 tests in 11.151s / OK
Docker MySQL: Ran 140 tests in 21.646s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```
