# Phase 5.2 · 三分钟演示脚本验收

[分镜与逐字稿](portfolio/demo-3min.md) 包含 7 个分镜，总长 180 秒；口播正文 440 字符，其中汉字 364 个。录屏尚未录制，由作者按脚本拍摄。

来源核对包括 `frontend/src/main.js`、`Sell.vue`、`Product.vue`、`Conversation.vue`、`Orders.vue`、`App.vue`、`Wallet.vue`、`Mine.vue`、`Catalog.vue` 和 `templates/market/login.html`。发布后路由跳商品详情，再回集市查看。Vue 用界面文案显示阶段，原始 `done` 由探针核对。示例初始 `good`，输入「九成新」仍归入 `good`，因此用「九五新」演示实际字段变化。交易页在两名演示账号之间提供原生切换按钮。

## 本机命令输出

命令块与[录制前检查](portfolio/demo-3min.md#开录前检查)一致。另用 Django 请求客户端和本地 MySQL 对发布、预订、模拟付款、留言、确认交接、钱包入账做隔离彩排，彩排事务最后回滚。真实 SSE 探针生成的审核草稿仍可查看。

```text
docker compose --profile model --profile observability up -d --wait: exit 0
beat running
db running healthy
embed running healthy
grafana running healthy
model running healthy
prometheus running healthy
redis running healthy
web running healthy
worker running
Health HTTP 200
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
Prometheus 初次查验：两个 target down
Prometheus 稍后复查：http://web:8000/metrics/ up
Prometheus 稍后复查：http://worker:9101/metrics up
Grafana dashboard: HTTP 200
Grafana anonymous: 拾集 可观测性总览, panels=13
seed_demo: 新增 0 件演示商品，0 笔模拟成交。
Seeded listings: 54 completed seeded orders: 46
All demo listings: 58 completed demo orders: 47
Historical fixture listings: 45
{"mode":"hybrid","samples":[95.0,109.0,128.0,145.0,159.0],"suggestion":"128.00"}
HTTP 200 content-type=text/event-stream; charset=utf-8
t=6641.01ms stage extract done engine=model
t=7860.56ms tool check_policy
t=8614.31ms tool search_similar_sales
t=9369.69ms tool check_duplicate
t=9894.39ms draft {"id": 454, "engine": "model", "next": "/sell/454/"}
t=9894.81ms done {"ok": true, "total_ms": 9779}
{"condition_before":"good","condition_after":"like_new","revision_turn":1,"simulated_payment":["pending","held","released"],"trade_final":"completed","wallet_delta":"+121.60"}
Rehearsal transaction rolled back; SSE draft remains available.
journal_balanced: PASS
account_balance: PASS
escrow_liability: PASS
gateway_clearing: PASS
revenue_fees: PASS
wallet_balances: PASS
order_payment_consistency: PASS
daily_metrics: PASS
git log --oneline -6 首行：a387422 docs: add portfolio architecture diagram and link validation
checked 188 links in 46 files, 0 broken
```

已核实历史种子有 45 笔固定历史商品样本。当前库附有此前操作留下的演示记录，实际为 58 件 `is_demo` 商品和 47 笔已完成演示订单。严格对账记录 48 笔支付，其中 47 次放款、1 次退款。附件中「seed_demo 写入 58 件商品 / 48 笔已成交订单」的数字属于不同统计口径，本脚本只报同一次耳机查询的 5 笔与 128.00 元。

彩排首次在阻止复制图片时传入 `NULL`，数据库拒绝非空图片字段并回滚。用模型原有空字节值重跑后通过，未改应用代码。监控在服务刚启动时短暂显示 `down`，后续复查已恢复。用户仍需亲自开录、切换窗口和试听。

## 本项改动统计

```text
 docs/portfolio/demo-3min.md | 71 +++++++++++++++++++++++++++++++++++++++++++++
 docs/portfolio/facts.md     |  5 ++++
 2 files changed, 76 insertions(+)
```
