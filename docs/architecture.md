# 拾集架构

## 系统总览（v0.4.1）

主图也提供[原生 SVG](portfolio/architecture.svg)，可以离线查看。演示栈的 Vue 入口直连 Daphne，生产覆盖层通过 Nginx 接入 Uvicorn。两套环境各用独立数据卷。

```mermaid
flowchart LR
  browser["浏览器 · Vue 3 SPA /app/"] -->|"HTTPS / WSS"| nginx["Nginx · 8088 跳转 8443"]
  browser -. "演示 8096" .-> web["Django ASGI · DRF、SSE、Channels"]
  cert["certificate · 一次性初始化"] -. "证书卷" .-> nginx
  nginx -->|"REST / WebSocket / SSE 关缓冲"| web
  web --> db[("MySQL 8.4 · 交易、账本、Outbox、修订")]
  web --> redis[("Redis 7 · 缓存、限流、Channels、Celery Broker")]
  web --> model["model:8097 · Qwen3.5-0.8B / llama.cpp"]
  web --> embed["embed:8098 · bge-small-zh-v1.5"]
  beat["Celery Beat"] -->|"定时任务"| redis
  redis -->|"任务队列"| worker["Celery Worker · 关单、Outbox、对账"]
  worker -->|"账本与 Outbox 中继"| db
  worker -->|"订单状态通知"| redis
  prom["Prometheus · 5 条告警"] -->|"抓取 /metrics/"| web
  prom -->|"抓取 9101"| worker
  grafana["Grafana · 13 个面板"] -->|"查询"| prom
```

| 部署 | Compose 服务 | 宿主机入口 |
| --- | --- | --- |
| 演示 · 9 个 | `db`、`redis`、`web`、`beat`、`worker`、`model`、`embed`、`prometheus`、`grafana` | Web `127.0.0.1:8096`，Prometheus `127.0.0.1:9090`，Grafana `127.0.0.1:3000`。MySQL 和 Redis 也绑定本机，具体见 [Compose 配置](../compose.yml)。 |
| 生产 · 11 个 | `nginx`、`web`、`worker`、`beat`、`db`、`redis`、`model`、`embed`、`prometheus`、`grafana` 和 `certificate` | 仅 Nginx 绑定 `127.0.0.1:8088` 和 `127.0.0.1:8443`，其余走私网。长驻 10 个，`certificate` 完成后退出。 |

生产配置对 `/api/v1/seller/drafts/stream/` 设置 `proxy_buffering off`。Web 演示进程使用 Daphne，生产用两个 Uvicorn 工作进程。两套的 `model` 与 `embed` 均走 Compose 私网；生产 Prometheus 和 Grafana 同样不映射宿主机端口，外部 `/metrics/` 返回 404。[配置验收](phase-5-1-architecture.md)

## 商品列表请求

```mermaid
flowchart TD
  vue["Vue 发起 GET 商品列表"] --> params["DRF 规范化查询、分类、排序、页码"]
  params --> cache["Redis 批量读缓存版本和结果"]
  cache --> match{"结果对应当前版本？"}
  match -->|是| hit["返回缓存页"]
  match -->|"否或缓存不可用"| sql["MySQL 查在售商品并分页"]
  sql --> fill["尽力写入带版本的结果，设置 TTL"]
  fill --> response["返回商品页"]
```

版本随列表相关写入的事务提交而切换。演示压测可显式绕过缓存。

## 订单状态机

```mermaid
stateDiagram-v2
  [*] --> Reserved: 预订成功
  Reserved --> Completed: 卖家确认交接
  Reserved --> Cancelled: 交易方取消或任务关单
  Completed --> [*]
  Cancelled --> [*]
```

预订将商品从在售置为预订，支付状态单独记录。确认交接后商品售出，取消则释放商品并更新版本号。重复预订和重复状态操作按服务层规则返回已有结果。MySQL 上的生成列唯一索引限制同一商品的有效订单。

## 数据关系

```mermaid
erDiagram
  AUTH_USER ||--o{ LISTING : sells
  AUTH_USER ||--o{ MARKET_ORDER : buys
  LISTING ||--o{ MARKET_ORDER : has
  MARKET_ORDER ||--o{ ORDER_EVENT : records
  MARKET_ORDER ||--o{ ORDER_NOTE : receives
  AUTH_USER ||--o{ ORDER_EVENT : acts
  AUTH_USER ||--o{ ORDER_NOTE : writes
  AUTH_USER ||--o{ SELLING_DRAFT : owns
  LISTING o|--o| SELLING_DRAFT : published_from
```

订单包含约定价格和关闭时间，事件记录动作人以及是否自动触发。草稿生成过程可以查成交和同名商品，发布时单独确认。草稿与订单只能由有权访问的账号读取。

## 缓存与消息流

```mermaid
sequenceDiagram
  participant U as 买家或卖家
  participant W as API / 订单服务
  participant D as MySQL
  participant C as Redis 缓存
  participant O as Outbox 中继
  participant L as Redis Channels
  participant S as 已授权的 WebSocket
  U->>W: 发起订单、留言或状态操作
  W->>D: 校验权限与状态，交易与 Outbox 事件一起提交
  D-->>W: 提交成功
  opt 商品列表变化
    W->>C: on_commit 更新列表版本
  end
  opt 有订单状态事件
    O->>D: 读取事件并去重
    O->>L: 推送订单组事件
    L-->>S: order_changed
    S->>W: 客户端重查订单
  end
```

未付款订单超期由同一服务层处理。订单留言依然通过 on_commit 通知，Worker 与 Web 可通过共享通道层互通。WebSocket 断线重连后，界面重新读取订单。Redis 不可用时的缓存降级不会撤销已经提交的交易。

## 模拟支付、账本与 Outbox

```mermaid
flowchart TD
  reserve["预订商品"] --> pending["买家发起模拟付款"]
  pending --> callback["验签并幂等处理回调"]
  callback -->|"订单仍待交接"| held["托管中，记付款凭证"]
  callback -->|"订单已取消"| late["记付款及退款凭证"]
  held -->|"卖家确认交接"| release["放款，记录净额和手续费"]
  held -->|"交易方取消"| refund["退款，冲回托管"]
  release --> tx["事务内记录 Outbox"]
  refund --> tx
  late --> tx
  held --> tx
  tx --> relay["中继与投递记录"]
  relay --> ws["订单 WebSocket 刷新"]
  relay --> metrics["日指标"]
```

## 可观测性数据流

```mermaid
flowchart LR
  Caller[客户端] -->|HTTP| Web[Django ASGI]
  Web -->|X-Request-ID| Caller
  Web --> Logs[按请求号检索的 JSON 日志]
  Web --> WebMetrics[Web /metrics/]
  Worker[Celery Worker] --> WorkerMetrics[Worker 9101]
  Prom[Prometheus] -->|抓取| WebMetrics
  Prom -->|抓取| WorkerMetrics
  Grafana[Grafana] -->|查询| Prom
  Prom --> Rules[Outbox、对账和 HTTP 告警规则]
```

Web 的各个进程写入容器内指标目录，抓取时汇总。Celery 父进程提供采集端点，任务进程通过单独目录更新指标。演示监控绑定本机，生产覆盖层只在内部网络采集。见[监控与告警](phase-3-2-monitoring.md)。

## AI 帮卖数据流

```mermaid
flowchart LR
  B[卖家浏览器] -->|POST 与 Session CSRF| API[DRF 同步或 SSE 接口]
  API --> A[草稿生成与修订]
  A --> M[结构化模型客户端]
  M --> G[Qwen 生成模型 8097]
  A --> P[相似成交定价]
  P -->|先筛候选| SQL[(MySQL)]
  P --> E[向量批处理客户端]
  E --> R[(Redis 向量缓存)]
  E -->|缺失向量| V[BGE 嵌入模型 8098]
  A --> T[五个只读工具]
  T --> SQL
  A -->|白名单补丁与审计| SQL
  A -->|真实阶段或草稿 ID| B
  B -->|卖家确认发布| API
```

分类、成色、时间窗口及样本源由 SQL 约束。模型选择只读工具，参数由草稿字段构造。草稿修订审计与字段更新在同一事务提交。嵌入服务故障时回退到 TF-IDF，生成模型提取故障时走文字规则。

## 组件速查表

| 组件 / 机制 | 代码位置 | 端口 / 路由 | 一句话职责 | 证据链接 |
| --- | --- | --- | --- | --- |
| Web | [ops/web.sh](../ops/web.sh) | 私网 `web:8000` | 提供 Vue 页面、REST、SSE 和订单 WebSocket | [生产部署](phase-1-4-production.md) |
| Worker | [market/tasks.py](../market/tasks.py) | 采集端口 `9101` | 关单、Outbox 中继、定时对账 | [Outbox](outbox.md) |
| Beat | [settings.py](../campus_market/settings.py) | Redis Broker | 向 Celery 队列投递定时任务 | [Outbox](outbox.md) |
| MySQL | [compose.yml](../compose.yml) | 私网 `3306` | 保存交易、账本、草稿和审计 | [账本](ledger.md) |
| Redis | [settings.py](../campus_market/settings.py) | 私网 `6379` | 供缓存、限流、Channels 与 Celery 使用 | [缓存 ADR](adr/0002-versioned-catalog-cache.md) |
| 本地生成模型 | [sell_model.py](../market/sell_model.py) | `model:8097` | 提取图文草稿并选择只读工具 | [回归证据](phase-4-5-regression-fix.md) |
| Embedding | [embeddings.py](../market/embeddings.py) | `embed:8098` | 批量生成中文向量，缺失时有回退路径 | [向量服务](phase-4-1-embedding-pricing.md) |
| Prometheus | [prometheus.yml](../ops/prometheus/prometheus.yml) | 演示 `9090` | 抓取 Web 与 Worker，加载告警规则 | [监控](phase-3-2-monitoring.md) |
| Grafana | [总览定义](../ops/grafana/dashboards/shiji-overview.json) | 演示 `3000` | 查询 Prometheus 并展示总览面板 | [面板验收](phase-4-4-docs.md) |
| Nginx | [nginx.conf](../ops/nginx.conf) | 生产 `8088` / `8443` | TLS 入口，转发 SSE 时关闭缓冲 | [TLS 流式验收](phase-4-2-sse-streaming.md) |
| 证书初始化 | [compose.prod.yml](../compose.prod.yml) | 私有证书卷 | 初始化本机自签证书后退出 | [生产部署](phase-1-4-production.md) |
| SSE | [sell_stream.py](../market/sell_stream.py) | `/api/v1/seller/drafts/stream/` | 推送工作流阶段和草稿结果 | [流式验收](phase-4-2-sse-streaming.md) |
| Outbox | [outbox.py](../market/outbox.py) | MySQL / Redis Channels | 事务内落事件，异步投递并记录进度 | [Outbox](outbox.md) |
| 复式账本与对账 | [ledger.py](../market/ledger.py) / [reconcile.py](../market/reconcile.py) | `reconcile_ledger --strict` | 记录模拟资金分录，核验订单和余额 | [账本](ledger.md) |
| 语义定价 | [pricing.py](../market/pricing.py) | `/api/v1/pricing/` | 从已成交样本召回并取中位数 | [召回评测](pricing-recall-eval.md) |
| 两阶段工具链 | [sell_agent.py](../market/sell_agent.py) | `/api/v1/seller/drafts/` | 先审核，增强失败时保留核心结果 | [回归证据](phase-4-5-regression-fix.md) |
| 修订审计 | [sell_revision.py](../market/sell_revision.py) | `/api/v1/seller/drafts/<pk>/revise/` | 以白名单补丁更新草稿并记录审计 | [修订评测](sell-agent-multiturn-eval.md) |
