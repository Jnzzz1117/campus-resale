# Phase 3.3 · 规模压测和 MySQL 查询计划

## 方法

- 演示网络 `shiji_default`，`grafana/k6:0.57.0`（k6 输出 `v0.57.0`）。Windows 宿主实测 AMD Ryzen 7 8845H，8 物理核、16 逻辑核、15.29 GiB 内存。k6 与服务同机，Docker stats 显示容器内存上限 7.406 GiB。
- `constant-vus` 固定负载，每档 60 秒，最多 10 秒收尾。4 个列表查询按 VU 分配，每次列表请求后有 10% 概率访问健康检查。汇总包含列表与健康请求，失败率使用 k6 的 HTTP 判定。
- 每档生成独立 32 位十六进制 `X-Shiji-Bench-Run`。正式计时前从演示 API 预热 4 个缓存键。缓存 TTL 为 45 秒，60 秒窗口内会发生重新填充。每档采样 Web 与 MySQL 容器 CPU 及内存。
- 64 个独立买家连接经屏障同时预订一件新商品，逐轮核对成功数、冲突数、订单数和商品状态，清理测试商品、订单与级联事件。命令保留固定的无可用密码测试账号，仅能在演示模式运行。

```powershell
docker pull grafana/k6:0.57.0
docker run --rm grafana/k6:0.57.0 version
docker network inspect --format '{{.Name}}' shiji_default
.\.venv\Scripts\python.exe ops/run_scale_bench.py
docker compose exec -T web python manage.py loadtest_contention --buyers 64 --rounds 5 --json
docker compose exec -T web python manage.py reconcile_ledger --strict
docker compose exec -T web python -m ops.explain_load_queries
.\.venv\Scripts\python.exe -m coverage run manage.py test market
.\.venv\Scripts\python.exe -m coverage report
```

## 读压测

| VU | 请求数 | RPS | P50 ms | P95 ms | P99 ms | 失败率 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 50 | 8,979 | 149.21 | 322.38 | 430.66 | 591.76 | 0% |
| 150 | 9,029 | 148.60 | 970.97 | 1,271.47 | 1,383.58 | 0% |
| 500 | 8,627 | 138.97 | 3,609.33 | 3,905.66 | 4,123.75 | 0% |

按 P95 < 500 ms 且失败率 < 1% 的门槛，本次 60 秒实测达标的最高档位为 **50 VU、149.21 RPS**。越过 50 VU 与 150 VU 之间尚未细测的拐点后，吞吐先持平再下降，排队延迟明显累积。500 VU 当轮无失败，P95 超过门槛。

9 个资源快照中，Web CPU 为 118.66%–149.80%，MySQL 为 0.80%–9.05%。Web 采用单进程 Daphne，Python 层处理、事件循环、Redis 和访问日志均值得分段测量。快照与吞吐说明可优先检查 Web 容量，尚未分别测得 GIL、事件循环或日志的因果贡献。生产覆盖层是双 Worker，演示栈数字不可外推。

如果流量增长到本次达标点的 10 倍，先验证 Web 队列与尾延迟。改进顺序是让负载生成端和服务分机、记录应用与 Redis 分段耗时，再用同一数据对照 Daphne 与多 Worker ASGI。之后按热点及长尾数据的执行计划处理排序或缓存争用。本轮未测十倍流量。

局限包括单机同宿主、4 类固定查询、无思考时间、预热缓存、每档单次 60 秒、混入健康检查请求。未覆盖生产 TLS 链路压测、真实访问分布、长期稳定性或写入容量。

原始数据：[50 VU](../bench-results/k6-read-50.json) · [150 VU](../bench-results/k6-read-150.json) · [500 VU](../bench-results/k6-read-500.json) · [资源快照和 run ID](../bench-results/k6-resource-samples.json)。

## 并发预订

| 轮 | 成功 | 冲突 | 异常 | 订单 | P50 ms | P95 ms | 最慢 ms |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 63 | 0 | 1 | 396.026 | 436.810 | 443.080 |
| 2 | 1 | 63 | 0 | 1 | 192.875 | 246.161 | 260.971 |
| 3 | 1 | 63 | 0 | 1 | 210.843 | 265.750 | 272.494 |
| 4 | 1 | 63 | 0 | 1 | 144.358 | 187.575 | 194.305 |
| 5 | 1 | 63 | 0 | 1 | 136.999 | 174.800 | 182.831 |

合计 320 次，5 次成功、315 次业务冲突、0 次异常、0 次幂等返回。每轮商品均为 `reserved`。全样本 P50 173.345 ms，P95 414.064 ms，最慢 443.080 ms。执行前后临时商品均为 0。演示对账返回 8 项 `PASS`，48 笔支付、96 张凭证。详见[并发原始输出](../bench-results/contention.json)。

## MySQL EXPLAIN

| 查询与关键表 | type | key | rows | Extra |
| --- | --- | --- | ---: | --- |
| 商品列表 · `market_listing` | `ref` | `listing_catalog_idx` | 4 | `Using filesort` |
| 订单列表 · `market_order` | `ALL` | — | 49 | `Using filesort` |
| 定价候选 · `market_listing` | `ref` | `listing_pricing_idx` | 14 | `Using temporary; Using filesort` |
| 定价候选 · `market_order` | `ref` | `market_order_listing_id_9ace59d1_fk_market_listing_id` | 1 | `Using where` |
| 对账凭证 · `market_order` | `ALL` | — | 49 | — |
| 对账凭证 · `market_journalentry` | `ref` | `journal_one_kind_per_order` | 2 | — |
| 对账分录 · `market_ledgeraccount` | `ALL` | — | 4 | — |
| 对账分录 · `market_posting` | `ref` | `market_posting_account_id_6e5cb3ae_fk_market_ledgeraccount_id` | 59 | `Using where` |

`rows` 是优化器估算。快照中实际有 58 件商品、49 张订单、96 张凭证、239 条分录。列表与定价用到已有索引，排序仍存在。订单买卖双方 OR 查询扫描 49 张订单，定时对账遍历账本是当前实现的一部分。这个数据规模不足以支持新增索引，完整计划见 [EXPLAIN JSON](../bench-results/phase3-explain.json)。

`ruff check .` 返回 `All checks passed!`。覆盖率实测 `TOTAL 3566 276 92.26%`。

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
SQLite: Ran 104 tests in 9.444s / OK
Docker MySQL: Ran 104 tests in 14.077s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```
