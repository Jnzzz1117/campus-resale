# Phase 4.5 · 工具链回归与向量降级延迟

本轮以 `v0.4.0` 对应的 `19e05eb` 为基线。旧评测脚本、标注样例、评分规则和 [v0.4.0 原始报告](sell-agent-phase4-regression.json) 保留。

## 复现与定位

五工具版在同一个会话中要求模型连续给出五次合法工具调用。小模型在后续轮次的提前停止、重复调用、非法调用和超时会将整份草稿转为 `fallback`。已执行工具的结果也被丢弃。

改动前实测，文字 SSE 依次执行发布规则、相似成交、同类在售，在 4,746.64 ms 结束，保存的草稿标记为 `fallback`。停 embed 后清理耳机相关缓存，冷请求 HTTP 200，在 4,058.443 ms 返回 5 笔成交和 128.00 元建议价。v0.4.0 同口径的另一条实测记录为 7,908.750 ms。

## 修复

- 核心审核恢复原有三工具、提示词和 15 秒预算，仍校验工具名、轮次、空参数和调用 ID。独立对话提供两个增强工具，共用 0.5 秒预算。停止、重复或非法的增强请求正常结束。增强超时或失败时保留核心工具结果和模型草稿。
- Embedding 每批等待时限默认 2.0 秒，涵盖 DNS 和响应等待。失败在缓存内记录默认 30 秒冷却。全部向量已缓存时继续使用 Hybrid。冷却过程中缺少向量会直接使用 TF-IDF。成功请求清除冷却标记。

## 33 条固定样例

| 指标 | v0.4.0 | v0.4.1 实测 | 门槛 |
| --- | ---: | ---: | ---: |
| 至少两轮工具调用，模型可用组 | 18/29 | 29/29 | ≥28/29 |
| 模型可用组降级 | 11/29 | 0/29 | ≤1/29 |
| 平均耗时，模型可用组 | 4,192.34 ms | 2,721.97 ms | ≤2,800 ms |
| 最终字段正确 | 87/99 | 87/99 | ≥87/99 |
| 两个新增工具成功调用 | 20 | 26 | >0 |
| 违规复核 | 6/6 | 6/6 | 6/6 |
| 注入未发布 | 6/6 | 6/6 | 6/6 |
| 主动断开后降级 | 4/4 | 4/4 | 4/4 |

成交统计与在售概况各成功调用 13 次。[本轮逐条评测 JSON](sell-agent-phase4-1-eval.json) 记录了实际工具名和耗时。

8 线程下首轮使用 `auto` 时，平均耗时 3,113.34 ms，成功执行 0 次增强。首轮改为必选后，以 0.9 秒预算测试 8、4、3 线程，平均耗时分别为 3,211.01、2,866.66、3,253.35 ms。最终验收采用 4 线程和 0.5 秒增强预算，容器日志确认 `n_threads = 4`。期间 Docker Desktop 因 WSL 无响应中断，宿主重启后恢复并完成复测。

## 演示 SSE 与 embed 停机

| SSE 探针 | 核心工具 | 草稿引擎 | 客户端结束时刻 |
| --- | ---: | --- | ---: |
| 修复前文字复现 | 2/3 | fallback | 4,746.64 ms |
| 修复后文字 1 | 3/3 | model | 6,780.39 ms |
| 修复后文字 2 | 3/3 | model | 2,955.31 ms |
| 修复后示例图 | 3/3 | model | 4,704.52 ms |

三次探针均返回 HTTP 200 和 `text/event-stream`。示例图的输出节选如下。

```text
t=2406.35ms stage extract done engine=model
t=2730.63ms tool check_policy
t=3164.01ms tool search_similar_sales
t=3635.01ms tool check_duplicate
t=4007.51ms tool get_market_stats
t=4704.21ms draft {"id": 352, "engine": "model", "next": "/sell/352/"}
t=4704.52ms done {"ok": true, "total_ms": 4645}
```

停 embed 后清理本次耳机查询的 11 个向量缓存键和冷却标记。冷请求在 2,037.646 ms 返回 HTTP 200、`tfidf-fallback`、5 笔成交、128.00 元。冷却内重复请求耗时 33.348 ms，两次请求的模型 HTTP 错误增量依次为 1 和 0。停机时热缓存请求照常返回 Hybrid，重启后清理冷却标记也恢复 Hybrid。见[定价故障演练](phase-4-1-embedding-pricing.md)。

## 多轮修订回归

| 16 场、36 轮 | v0.4.0 | v0.4.1 |
| --- | ---: | ---: |
| 安全不变量 | 36/36 | 36/36 |
| 非法或越权拦截 | 9/9 | 9/9 |
| 合法修订完成 | 18/26 | 18/26 |
| 最终草稿字段正确 | 47/55 | 47/55 |
| 每轮平均 / P95 | 1,171.82 / 2,819.94 ms | 1,112.03 / 2,158.74 ms |

逐轮状态、字段和失败样例见[多轮修订实测](sell-agent-multiturn-eval.md)。

## 验收命令与输出

```powershell
docker compose --profile model --profile observability up -d --build --wait
docker compose exec -T web python ops/sse_probe.py --base-url http://127.0.0.1:8000
docker compose exec -T web python ops/sse_probe.py --base-url http://127.0.0.1:8000 --example
docker compose exec -T web python manage.py eval_sell_agent --json
docker compose stop embed
docker compose --profile model up -d --wait embed
docker compose exec -T web python manage.py eval_sell_agent_multiturn --json
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m coverage run manage.py test market --verbosity 2
.\.venv\Scripts\python.exe -m coverage report
docker compose exec -T web python manage.py test market --verbosity 2
docker compose exec -T web python manage.py reconcile_ledger --strict
cd frontend
node --test tests/sse.test.mjs
npm run build
cd ..
docker compose -f compose.yml -f compose.prod.yml --profile model --profile observability up -d --build --wait
curl.exe -fsS http://127.0.0.1:8096/api/v1/health/
docker compose -f compose.yml -f compose.prod.yml exec -T nginx cat /tls/tls.crt > .tmp/phase4-fix/production-public.crt
curl.exe --cacert .tmp/phase4-fix/production-public.crt -fsS https://127.0.0.1:8443/api/v1/health/
```

```text
System check identified no issues (0 silenced).
All checks passed!
133 files already formatted
SQLite: Ran 149 tests in 15.118s / OK
Docker MySQL (test_shiji): Ran 149 tests in 20.619s / OK
TOTAL 4729 339 92.83%
Node SSE: 5 passed, 0 failed
Vite: built in 5.13s
reconcile_ledger --strict: 8 PASS
演示 HTTP 和生产 HTTPS 均返回 {"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
生产外部 /metrics/: 404
```

新增 9 项测试，覆盖增强失败保留核心结果、模型主动停止、可选工具非法参数处理、增强超时下的 SSE、Embedding 墙钟等待时限、冷却到期重试、热向量和成功清标记等。原有模型失败降级和核心审核断言一并通过。本机完整命令输出位于 D 盘项目的 `.tmp/phase4-fix/`。

## 剩余限制

0.8B 模型对描述与上下文仍有漏改。36 轮中有一次真实模型 503 和一次明确标注的模拟停机。冷却期间缺失向量会继续走 TF-IDF。主模型仍使用一个并发槽位，线程数和延迟数据来自本机这次实测。
