# 拾集 · 简历项目条目

主投 Python 全栈实习时选 B。只选一个版本，按能解释的部分保留条目。项目初稿由 Codex 辅助生成，本机验证、阶段验收和迭代记录可查。面试口径见[口述稿](interview-script.md)，原始数字见[速查表](facts.md)。

## A · 精简版

**拾集 · 校园二手交易与智能帮卖平台**

**技术栈** Django 5.2、DRF 3.18、MySQL 8.4、Redis 7、Celery 5.7、Channels 4、Daphne / Uvicorn、Vue 3、Element Plus、Vite、Docker Compose、llama.cpp + Qwen3.5-0.8B、bge-small-zh-v1.5、Prometheus / Grafana、k6

- 实现带行锁、版本号与唯一索引的预订，单机五轮争抢得到 5 次成功、315 次业务冲突、0 次异常。
- 实现模拟托管与复式分录，事务内写 Outbox，经 Celery 中继，严格对账 8 PASS。
- 拆分模型的核心审核与可选工具，在线组多轮完成从 18/29 恢复到 29/29，降级 0/29。

适合一页简历放两个项目。并发命中条件与业务冲突最容易被追问。

## B · 完整版

**拾集 · 校园二手交易与智能帮卖平台**

**技术栈** Django 5.2、DRF 3.18、MySQL 8.4、Redis 7、Celery 5.7、Channels 4、Daphne / Uvicorn、Vue 3、Element Plus、Vite、Docker Compose、llama.cpp + Qwen3.5-0.8B、bge-small-zh-v1.5、Prometheus / Grafana、k6

- 实现带行锁、版本号与唯一索引的预订，单机五轮争抢得到 5 次成功、315 次业务冲突、0 次异常。
- 实现模拟托管与复式分录，事务内写 Outbox，经 Celery 中继，严格对账 8 PASS。
- 改造 SQL 初筛与向量词面召回，在 40 条模拟标注上把 Recall@5 从 0.3259 提到 0.4667。
- 实现草稿阶段 SSE，TLS 文本探针在 5,332.22 ms 收到结束帧，工具降级时仍保存草稿。
- 拆分模型的核心审核与可选工具，在线组多轮完成从 18/29 恢复到 29/29，降级 0/29。
- 验证 SQLite 和容器 MySQL 各通过 149 项测试，本机行覆盖率 92.83%，覆盖越权、并发和降级。

适合主投 Python 全栈实习，简历以拾集为主项目。优先准备从前台订单到数据库分录的讲解。

## C · 后端 / 交易侧重版

**拾集 · 校园二手交易与智能帮卖平台**

**技术栈** Django 5.2、DRF 3.18、MySQL 8.4、Redis 7、Celery 5.7、Channels 4、Daphne / Uvicorn、Vue 3、Element Plus、Vite、Docker Compose、llama.cpp + Qwen3.5-0.8B、bge-small-zh-v1.5、Prometheus / Grafana、k6

- 实现带行锁、版本号与唯一索引的预订，单机五轮争抢得到 5 次成功、315 次业务冲突、0 次异常。
- 实现模拟托管与复式分录，事务内写 Outbox，经 Celery 中继，严格对账 8 PASS。
- 实现 Redis 版本化列表缓存，固定查询三轮实验中，每轮列表路径 SQL 从 4,000 次降至 0 次。
- 验证本机固定读场景，50 VU 时达到 149.21 RPS、P95 430.66 ms，通过预设门槛。
- 验证 SQLite 和容器 MySQL 各通过 149 项测试，本机行覆盖率 92.83%，覆盖越权、并发和降级。

适合后端、交易系统方向。最容易被追问的是 Outbox 重试、重复通知和缓存失效。

## D · AI 应用侧重版

**拾集 · 校园二手交易与智能帮卖平台**

**技术栈** Django 5.2、DRF 3.18、MySQL 8.4、Redis 7、Celery 5.7、Channels 4、Daphne / Uvicorn、Vue 3、Element Plus、Vite、Docker Compose、llama.cpp + Qwen3.5-0.8B、bge-small-zh-v1.5、Prometheus / Grafana、k6

- 改造 SQL 初筛与向量词面召回，在 40 条模拟标注上把 Recall@5 从 0.3259 提到 0.4667。
- 实现草稿阶段 SSE，TLS 文本探针在 5,332.22 ms 收到结束帧，工具降级时仍保存草稿。
- 拆分模型的核心审核与可选工具，在线组多轮完成从 18/29 恢复到 29/29，降级 0/29。
- 实现向量请求超时和失败冷却，停 embed 后冷请求在 2,037.646 ms 返回 TF-IDF 报价。
- 实现草稿修订白名单、行锁复核和审计，模拟评测拦截非法和越权 9/9，安全不变量 36/36。

适合 AI 应用或 Agent 开发实习。重点准备还会漏改什么、模型降级如何区分，以及召回的假报价和误差。

## 六类应避开的表述

1. 容量宣传语。压测是固定读请求，写明 VU、P95 与达标条件能让读者判断负载范围。
2. 跨系统一致性承诺。经济状态与复式分录都在同一个 MySQL 事务里处理。
3. 大型服务架构标签。这个演示使用单机 Compose 配置，组件职责能直接从拓扑和代码核对。
4. 线上稳定性承诺。仓库只有本机、容器测试和短时压测的记录。
5. 用户量与交易量宣传。商品、订单和余额是模拟演示数据。
6. 模型训练或权重研发。这里使用公开权重与 llama.cpp，工作集中在应用编排、边界、降级和评测。
