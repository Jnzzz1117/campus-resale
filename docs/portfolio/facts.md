# 作品集数字速查

按仓库证据的原文记数。每行可在右侧文件里直接查找。

<!-- FACTS:START -->
| 数值（原文写法） | 含义 / 口径 | 证据文件（仓库相对路径） |
| --- | --- | --- |
| 149 | SQLite 与容器 MySQL 各通过的测试数 | docs/phase-4-5-regression-fix.md |
| 92.83% | 本机 market 与 campus_market 行覆盖率 | docs/phase-4-5-regression-fix.md |
| 8 PASS | 严格账本对账通过项 | docs/phase-4-5-regression-fix.md |
| 149.21 | k6 50 VU 单机读场景，RPS | docs/phase-3-3-loadtest.md |
| 148.60 | k6 150 VU 单机读场景，RPS | docs/phase-3-3-loadtest.md |
| 138.97 | k6 500 VU 单机读场景，RPS | docs/phase-3-3-loadtest.md |
| 430.66 | k6 50 VU 的 P95，毫秒，本次最高达标档 | docs/phase-3-3-loadtest.md |
| 1,271.47 | k6 150 VU 的 P95，毫秒 | docs/phase-3-3-loadtest.md |
| 3,905.66 | k6 500 VU 的 P95，毫秒 | docs/phase-3-3-loadtest.md |
| 5 次成功 | 64 买家对同一商品发起预订，五轮合计 | docs/phase-3-3-loadtest.md |
| 315 次业务冲突 | 同一组并发预订返回的业务冲突 | docs/phase-3-3-loadtest.md |
| 0 次异常 | 同一组并发预订观察到的异常数 | docs/phase-3-3-loadtest.md |
| 29/29 | 33 条固定样例中，在线组完成至少两轮工具调用 | docs/phase-4-5-regression-fix.md |
| 0/29 | 同一次 v0.4.1 评测的在线组降级 | docs/phase-4-5-regression-fix.md |
| 2,721.97 ms | 同一次 v0.4.1 评测的在线组平均耗时 | docs/phase-4-5-regression-fix.md |
| 87/99 | 同一次 v0.4.1 评测的最终草稿字段 | docs/phase-4-5-regression-fix.md |
| 18/29 | v0.4.0 在线组完成至少两轮工具调用 | docs/phase-4-5-regression-fix.md |
| 11/29 | v0.4.0 在线组降级 | docs/phase-4-5-regression-fix.md |
| 4,192.34 ms | v0.4.0 同评测的在线组平均耗时 | docs/phase-4-5-regression-fix.md |
| 47/55 | 多轮修订最终字段正确数 | docs/sell-agent-multiturn-eval.md |
| 18/26 | 多轮修订中合法请求准确完成数 | docs/sell-agent-multiturn-eval.md |
| 9/9 | 多轮修订中非法输入及越权拦截 | docs/sell-agent-multiturn-eval.md |
| 11/19 | 第 2 轮及以后合法请求上下文正确 | docs/sell-agent-multiturn-eval.md |
| 36/36 | 多轮修订的安全不变量 | docs/sell-agent-multiturn-eval.md |
| 40 条 | 定价召回的模拟数据库标注查询 | docs/pricing-recall-eval.md |
| 0.3259 | TF-IDF 的 Recall@5 | docs/pricing-recall-eval.md |
| 0.4667 | Embedding 与 Hybrid 的 Recall@5 | docs/pricing-recall-eval.md |
| 7.69% | TF-IDF 与 Hybrid 在 13 条负例中的假报价率 | docs/pricing-recall-eval.md |
| 0% | Embedding 在同一批负例中的假报价率 | docs/pricing-recall-eval.md |
| 0.3889 | TF-IDF 已报价正例的 MAE，元 | docs/pricing-recall-eval.md |
| 0.8077 | Embedding 与 Hybrid 各自已报价正例的 MAE，元 | docs/pricing-recall-eval.md |
| 512 | 本地 BGE 的向量维度 | docs/phase-4-1-embedding-pricing.md |
| 2,037.646 ms | 停 embed 并清冷缓存后的实际回退耗时 | docs/phase-4-5-regression-fix.md |
| 5,332.22 ms | 独立 TLS 文本 SSE 运行的结束帧时刻，该次工具流程降级 | README.md |
| 13 个面板 | Grafana 总览面板数 | docs/phase-5-1-architecture.md |
| 18 族 | Web /metrics/ 当前导出的 shiji 指标 | docs/phase-5-1-architecture.md |
| 5 条告警 | Prometheus 实际加载规则 | docs/phase-5-1-architecture.md |
| 5 个只读工具 | 帮卖的核心审核与增强工具总数 | 简历与面试.md |
| 10 轮 | 单份草稿修订上限 | docs/phase-4-3-tools-multiturn.md |
| 20/min | 每账号 seller_revise 限流 | campus_market/settings.py |
<!-- FACTS:END -->

## 口径说明

- 模拟数据包括演示库的商品、成交、钱包与 40 条定价标注。标注由单人完成，阈值在同一批数据上校准。Recall@5 统计正例，假报价率统计负例，MAE 只统计各模式成功报价的正例。
- k6 三档各测 60 秒，在同一宿主、固定读请求和预热缓存条件下执行。50 VU 是同时满足 P95 < 500 ms 与失败率 < 1% 的最高实测档。并发预订是单独对同一商品的固定五轮实验。
- 工具回归数据来自同一份 33 条固定样例及同一份 v0.4.1 报告。多轮修订是另一套 16 场 36 轮评测，平均 1,112.03 ms、P95 2,158.74 ms。HTTPS 分帧是独立的旧版 TLS 探针，用时属于该次运行。
- Compose 演示 9 个服务，生产覆盖层 11 个服务，其中 10 个长驻。Embedding 故障的 v0.4.0 冷请求为 7,908.750 ms。修复以 2.0 秒墙钟预算和 30 秒冷却隔离服务故障。耳机初始模拟样本价格是 95、109、128、145、159 元，建议价 128.00 元。[架构复核](../phase-5-1-architecture.md) · [向量故障演练](../phase-4-1-embedding-pricing.md) · [当前演示栈](../phase-5-2-demo-script.md)

- Redis 列表固定查询实验共 3 轮，每轮列表路径 SQL 从 4,000 次降到 0 次，单位和异常尾延迟见[根 README](../../README.md#验证命令)与[三轮原始数据](../../bench-results/catalog.json)。

## 简历引用边界

- 写 k6 吞吐时带上 VU、P95 和门槛。500 VU 的尾延迟超过门槛，138.97 RPS 仅描述这一档固定读请求。
- 写召回时同时交代模拟标注、假报价率与 MAE。Hybrid 改善 Recall@5，假报价仍存在，已报价正例的 MAE 也变大。
- 写工具链时把失败基线和修复数据放在一起。v0.4.0 的 18/29 和 11/29 描述回归，v0.4.1 的 29/29 和 0/29 描述修复。
- 测试数字描述本机质量门禁，单机结果只覆盖所列场景。公开资料里描述为模拟担保交易与本地推理。
