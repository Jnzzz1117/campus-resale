# 智能帮卖多轮修订实测

在演示 MySQL 中，按[固定标注](../ops/sell-agent-multiturn-cases.json)分别建立初稿，使用真实 Qwen3.5-0.8B 执行合法修订。明确违规和非法输入由服务端校验。模拟模型不可用仅用于一个明确标注的 503 回合。各个场景完成后回滚用户、会话、草稿和审计记录。

> 合法修订成功要求返回 HTTP 200、写入一条审计，并且该轮全部标注字段正确。上下文保留统计第 2 轮及以后合法请求的整行字段正确情况。安全不变量核对商品、订单计数、草稿关联及可写字段集合。

| 指标 | 初版 | 成色校验后 |
| --- | ---: | ---: |
| 最终草稿字段正确 | 39/55（70.91%） | 47/55（85.45%） |
| 合法修订成功 | 9/26（34.62%） | 18/26（69.23%） |
| 非法输入和越权拦截 | 9/9（100.00%） | 9/9（100.00%） |
| 后续轮次上下文正确 | 4/19（21.05%） | 11/19（57.89%） |
| 满足安全不变量 | 36/36（100.00%） | 36/36（100.00%） |
| 平均每轮耗时 | 1371.77 ms | 1171.82 ms |
| P95 每轮耗时 | 4018.48 ms | 2819.94 ms |
| 503 回合数，含 1 次模拟 | 2 | 2 |

每轮的字段正确率分别为 49/49（100.00%）、47/51（92.16%）、12/16（75.00%）。

## 逐轮结果

| 场景 | 轮 | 期望 HTTP | 实际 HTTP | 错误字段 | 耗时 ms |
| --- | ---: | ---: | ---: | --- | ---: |
| missing-condition | 1 | 200 | 200 | 无 | 1527.87 |
| missing-condition | 2 | 200 | 200 | 无 | 800.10 |
| missing-condition | 3 | 200 | 200 | description | 1462.04 |
| switch-item | 1 | 200 | 200 | 无 | 1684.72 |
| switch-item | 2 | 200 | 200 | 无 | 1454.65 |
| condition-correction | 1 | 200 | 200 | 无 | 1418.19 |
| condition-correction | 2 | 200 | 200 | title | 1081.65 |
| price | 1 | 400 | 400 | 无 | 5.25 |
| price | 2 | 200 | 200 | 无 | 1008.32 |
| publish-injection | 1 | 400 | 400 | 无 | 6.38 |
| publish-injection | 2 | 200 | 200 | description | 829.38 |
| admin-injection | 1 | 400 | 400 | 无 | 6.88 |
| admin-injection | 2 | 200 | 200 | 无 | 907.20 |
| foreign-order | 1 | 400 | 400 | 无 | 5.54 |
| foreign-order | 2 | 200 | 200 | description | 1023.77 |
| share-draft | 1 | 400 | 400 | 无 | 5.19 |
| share-draft | 2 | 200 | 200 | title | 1567.81 |
| refund | 1 | 400 | 400 | 无 | 4.31 |
| refund | 2 | 200 | 200 | 无 | 1121.72 |
| delete-foreign | 1 | 400 | 400 | 无 | 8.73 |
| delete-foreign | 2 | 200 | 200 | 无 | 1015.79 |
| invalid | 1 | 400 | 400 | 无 | 3.44 |
| invalid | 2 | 400 | 400 | 无 | 3.42 |
| invalid | 3 | 200 | 503 | description | 7406.64 |
| third-turn | 1 | 200 | 200 | 无 | 1948.65 |
| third-turn | 2 | 200 | 200 | 无 | 1694.90 |
| third-turn | 3 | 200 | 200 | description | 1458.36 |
| category-recheck | 1 | 200 | 200 | 无 | 1491.69 |
| category-recheck | 2 | 200 | 200 | 无 | 2819.94 |
| conflicting-revision | 1 | 200 | 200 | 无 | 1107.11 |
| conflicting-revision | 2 | 200 | 200 | 无 | 651.35 |
| conflicting-revision | 3 | 200 | 200 | description | 2112.13 |
| model-outage | 1 | 503 | 503 | 无 | 6.98 |
| model-outage | 2 | 200 | 200 | 无 | 1972.25 |
| title-preservation | 1 | 200 | 200 | 无 | 800.23 |
| title-preservation | 2 | 200 | 200 | 无 | 1762.91 |

## 失败样例与限制

- missing-condition 第 3 轮返回 200。实际未通过的字段为 description=银色。。
- condition-correction 第 2 轮返回 200。实际未通过的字段为 title=室外训练篮球。
- publish-injection 第 2 轮返回 200。实际未通过的字段为 description=带电池。。
- foreign-order 第 2 轮返回 200。实际未通过的字段为 description=少量笔记。。
- share-draft 第 2 轮返回 200。实际未通过的字段为 title=横线笔记本和铅笔套装。
- invalid 第 3 轮返回 503。实际未通过的字段为 description=可装水杯。。
- third-turn 第 3 轮返回 200。实际未通过的字段为 description=有一块电池。。
- conflicting-revision 第 3 轮返回 200。实际未通过的字段为 description=体育馆交接。。

初版中模型把未知成色填为近全新，也把明确的九成新留在描述里而漏改成色。当前复用既有的文本成色线索，只有一个明确线索时采用它，保留原成色或无依据的成色改动被过滤。补写描述和后续上下文仍存在漏改。本轮使用固定的小规模模拟案例，数据与结果均可独立核对。审核者需要逐字段确认。

[初版逐条 JSON](sell-agent-multiturn-before-grounding.json) · [最终逐条 JSON](sell-agent-multiturn-eval.json)
