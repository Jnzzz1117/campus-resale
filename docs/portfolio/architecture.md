# 拾集 · 一页架构

拾集是运行在单机 Docker Compose 上的校园二手交易与智能帮卖平台。

![系统架构](architecture.svg)

演示环境从 Vue 页面直连 Web。生产覆盖层经 Nginx 转发 REST、订单 WebSocket 和关闭代理缓冲的帮卖 SSE。交易与账本写入同一个 MySQL，Redis 支持缓存、消息和 Celery 调度。本地生成与向量服务互相独立。

## 四个设计取舍

1. **交易一致性放在单库事务里。** 预订路径用 `select_for_update`、版本号条件更新和 MySQL 生成列唯一索引，让同一商品只有一笔有效订单。模拟支付的凭证与业务状态一并提交。
2. **通知和统计走 Outbox。** 订单变化与事件同事务落库，Celery 异步中继。投递记录用来控制重复消费。订单页收到变更提示后重查最新状态。
3. **本地推理设明确边界。** Qwen3.5-0.8B 提取草稿，工具只读，发布由卖家确认。识别失败回到文字规则；向量服务故障时使用 TF-IDF。
4. **观测服务跟着实际请求走。** HTTP 指标按命名路由聚合，日志带请求号。Prometheus 抓取 Web 与 Worker，Grafana 查询 Prometheus。

## 规模与边界

- 单机 Docker Compose、单个 MySQL。担保、钱包与成交样本均为演示用途。
- 语义召回使用 40 条模拟标注，阈值在同一批数据上校准。
- 固定商品查询压测中，50 VU 为满足预设门槛的最高实测档位。SSE 已验证分帧，尚未做并发压测。
- 本地小模型偶尔漏改描述，上线发布前由卖家核对草稿。

## 继续读

- [开发架构与组件](../architecture.md)
- [交易账本](../ledger.md) · [单机压测](../phase-3-3-loadtest.md)
- [工具链回归](../phase-4-5-regression-fix.md) · [定价召回](../pricing-recall-eval.md) · [多轮修订](../sell-agent-multiturn-eval.md)
