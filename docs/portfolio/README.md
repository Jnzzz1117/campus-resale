# 拾集 · 校园二手交易与智能帮卖平台

把校园二手交易、模拟账本与本地智能帮卖接进一个应用。

**Django 全栈** · **交易一致性** · **本地 LLM Agent**

![系统架构](architecture.svg)

## 3 分钟看完

| 能力 | 一句话 | 证据 |
| --- | --- | --- |
| 并发预订 | 行锁、版本号和唯一索引共同约束同一商品的有效订单 | [并发实测](../phase-3-3-loadtest.md#并发预订) |
| 模拟担保交易 | 模拟付款、放款和退款进同一套复式账本，Celery 中继状态通知 | [账本](../ledger.md) · [Outbox](../outbox.md) |
| 语义定价 | SQL 筛选成交样本，向量和词面召回共同辅助报价 | [定价评测](../pricing-recall-eval.md) |
| 流式帮卖 | 页面收到识别、工具和保存事件，卖家审核后发布 | [SSE 验收](../phase-4-2-sse-streaming.md) |
| 五工具与修订 | 核心审核和可选统计分段，修订保留白名单与审计 | [工具回归](../phase-4-5-regression-fix.md) · [逐轮修订](../sell-agent-multiturn-eval.md) |
| 可观测性和压测 | Prometheus 采集 Web 与 Worker，Grafana 展示运行状态，k6 测固定列表读场景 | [监控](../phase-5-1-architecture.md) · [读压测](../phase-3-3-loadtest.md) |

## 核心数字

| 实测 | 口径 |
| --- | --- |
| 149 项测试 | 本机 SQLite 与 Docker MySQL 各自通过 |
| 92.83% | `market` 与 `campus_market` 的本机 Python 行覆盖率 |
| 8 PASS | 模拟账本严格对账 |
| 149.21 / 148.60 / 138.97 RPS | k6 的 50、150、500 VU 三档，只有 50 VU 达到预设门槛 |
| 29/29，0/29 | 固定评测在线组完成至少两轮工具、在线组降级 |
| 5 个只读工具 | 核心审核和可选统计分开暴露 |
| 40 条 | 语义定价评测的模拟查询标注 |
| 13 个面板 | Grafana 拾集总览 |

数字的原始口径和逐条证据见[数字速查](facts.md)。

## 怎么读这个仓库

1. 架构和服务关系，先看[一页架构](architecture.md)和[开发架构](../architecture.md)。
2. 交易和账本，先看[预订与模拟支付](../phase-2-5-interfaces.md)、[账本设计](../ledger.md)和[事件中继](../outbox.md)。
3. AI 帮卖，按[召回评测](../pricing-recall-eval.md)、[流式接口](../phase-4-2-sse-streaming.md)、[工具回归](../phase-4-5-regression-fix.md)和[多轮修订](../sell-agent-multiturn-eval.md)阅读。
4. 工程化，按[运行手册](../runbook.md)、[监控](../phase-3-2-monitoring.md)和[k6 实测](../phase-3-3-loadtest.md)阅读。

## 本地跑起来

在 Windows PowerShell 7 中进入仓库，确认 Docker Desktop 已启动、Docker 已在 PATH 中，并按[全栈初始化](../../README.md#全栈版启动与验收)准备环境。模型权重由本机下载，位置与命令见[本地模型环境](../../README.md#本地模型环境)。

```powershell
docker compose --profile model --profile observability up -d --build --wait
curl.exe -fsS http://127.0.0.1:8096/api/v1/health/
Start-Process 'http://127.0.0.1:8096/app/'
```

## 三分钟演示

[录屏分镜、逐字稿和失败预案](demo-3min.md)

<!-- DEMO_VIDEO_LINK -->
录屏链接：待录制后补充

## 简历与面试

[四版简历条目](resume-bullets.md) · [口述稿与追问](interview-script.md) · [五张 STAR 卡](star-stories.md)

## AI 协助与本人验证

项目的代码初稿由 Codex 辅助生成。作者在本机运行项目并逐阶段核对页面、测试和异常路径。发现工具链回归时，作者提出整改要求，用固定样例验证改动。每项可复跑的数据都指向源码、设置或命令输出。面试介绍以能解释和现场验证的部分为准。

## 边界与已知限制

- 模拟担保和钱包用于演示预订、放款与退款。
- 部署范围是单机 Docker Compose 与单个 MySQL。
- 本地 Qwen3.5-0.8B 仍可能漏改描述，卖家需要审核。
- 定价使用 40 条单人模拟标注，阈值也在同一批数据上校准。
- SSE 已验证分帧与降级，尚未做并发压测。
- 商品、成交、钱包余额和压测数据均属于演示或测试。
