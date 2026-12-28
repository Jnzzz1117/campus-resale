[![CI](https://github.com/Jnzzz1117/campus-resale/actions/workflows/ci.yml/badge.svg)](https://github.com/Jnzzz1117/campus-resale/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Jnzzz1117/campus-resale)](https://github.com/Jnzzz1117/campus-resale/releases/latest)
![149 tests](https://img.shields.io/badge/tests-149-238636)
![coverage 92.83%](https://img.shields.io/badge/coverage-92.83%25-238636)
![Python 3.13](https://img.shields.io/badge/Python-3.13-3776ab)

# 拾集 · 校园二手交易与智能帮卖平台

面向校园场景的全栈交易应用，支持单件商品的并发预订、实时订单和本地模型帮卖。

作品集：[入口](docs/portfolio/README.md) · [架构图](docs/portfolio/architecture.md) · [演示脚本](docs/portfolio/demo-3min.md) · [简历要点](docs/portfolio/resume-bullets.md) · [面试稿](docs/portfolio/interview-script.md)

- 商品发布、筛选、预订、面交留言，以及未付款订单的超时关单。
- 模拟担保支付、复式记账、Outbox 订单通知及对账。
- 公开商品列表缓存、相似成交检索和可追溯建议价。
- 从图文生成草稿、多轮只读工具调用和卖家确认发布。

![系统架构](docs/portfolio/architecture.svg)

## 30 秒读懂拾集

| 能力 | 实现 | 证据 |
| --- | --- | --- |
| 并发预订 | 行锁、版本号与唯一索引约束有效订单，固定实验记录 315 次业务冲突、0 次异常 | [并发预订](docs/phase-3-3-loadtest.md#并发预订) |
| 模拟担保交易 | 托管、放款、退款写复式分录，严格对账 8 PASS | [账本](docs/ledger.md) · [对账实测](docs/phase-5-2-demo-script.md) |
| 语义定价 | 40 条模拟标注，Hybrid 的 Recall@5 为 0.4667 | [召回评测](docs/pricing-recall-eval.md) |
| SSE 智能帮卖 | 页面逐步收到识别、工具和草稿保存结果 | [流式探针](docs/phase-4-2-sse-streaming.md) |
| 工具与修订 | 两阶段只读工具在在线组完成 29/29，草稿修订留审计 | [固定样例回归](docs/phase-4-5-regression-fix.md) |
| 可观测性 | Prometheus 抓取 Web 与 Worker，Grafana 总览 13 个面板 | [监控拓扑](docs/phase-5-1-architecture.md) |

## 文档索引

- [作品集入口](docs/portfolio/README.md) · [一页架构](docs/portfolio/architecture.md) · [录屏脚本](docs/portfolio/demo-3min.md) · [简历条目](docs/portfolio/resume-bullets.md) · [口述稿](docs/portfolio/interview-script.md) · [数字速查](docs/portfolio/facts.md)
- [架构与流程图](docs/architecture.md)
- ADR [基础设施](docs/adr/0001-mysql-redis-celery-channels.md)、[版本化缓存](docs/adr/0002-versioned-catalog-cache.md)、[本地模型与规则兜底](docs/adr/0003-local-model-and-rule-fallback.md)
- [Phase 1 设计](docs/phase-1-design.md) · [工具链](docs/phase-1-1-toolchain.md) · [覆盖率](docs/phase-1-2-coverage.md) · [CI](docs/phase-1-3-ci.md)
- [生产化](docs/phase-1-4-production.md) · [恢复演练](docs/phase-1-5-backup.md) · [文档与最终验收](docs/phase-1-6-documentation.md)
- [备份恢复手册](docs/runbook.md) · [Redis 压测](bench-results/catalog.json) · [帮卖评测](docs/sell-agent-eval.md) · [定价评测](docs/pricing-eval.md)

- [Phase 2 设计](docs/phase-2-design.md) · [复式账本](docs/ledger.md) · [Outbox](docs/outbox.md) · [对账明细](docs/phase-2-reconcile.json)
- [账本验收](docs/phase-2-1-ledger.md) · [支付验收](docs/phase-2-2-payments.md) · [Outbox 验收](docs/phase-2-3-outbox.md) · [对账验收](docs/phase-2-4-reconcile.md) · [真实演示](docs/phase-2-5-interfaces.md) · [最终验收](docs/phase-2-6-docs.md)

- [Phase 3 设计](docs/phase-3-design.md) · [指标与结构化日志](docs/phase-3-1-observability.md) · [监控与告警](docs/phase-3-2-monitoring.md) · [规模压测](docs/phase-3-3-loadtest.md) · [最终验收](docs/phase-3-4-docs.md)

- [Phase 4 语义定价](docs/phase-4-1-embedding-pricing.md) · [召回评测](docs/pricing-recall-eval.md) · [SSE 与 HTTPS 实测](docs/phase-4-2-sse-streaming.md) · [工具、修订与评测](docs/phase-4-3-tools-multiturn.md) · [Phase 4 最终验收](docs/phase-4-4-docs.md)

## 技术栈

- 服务端使用 Django 5.2、DRF 3.18 和 drf-spectacular。会话使用 Session 与 CSRF 保护。MySQL 8.4 存储全栈版数据，Redis 7 支持商品缓存与消息。
- Django Channels 4 与 Daphne 提供 WebSocket。Celery 5.7 的 Worker 执行关单任务，Beat 定时调度。
- 前端使用 Vue 3、Element Plus、Vue Router 和 Vite。Docker Compose 启动各服务。llama.cpp 容器运行本地 Qwen3.5-0.8B 视觉模型。

## 全栈版启动与验收

打开 [Vue 集市](http://127.0.0.1:8096/app/)。当前部署由 Docker Compose 管理，项目源码、本地模型、数据迁移备份和验证记录都在 D 盘。后续可以双击 `start.cmd`，也可以用下方命令启动。

```powershell
py -3.13 ops/init_env.py
docker compose --profile model up -d --build --wait
```

在 PyCharm 里打开整个项目后，也可以在顶部运行配置下拉框选择「启动拾集」，点击绿色运行按钮。它和 `start.cmd` 共用同一启动入口，会启动 Compose 并打开浏览器。

模型权重位于 `local-model`，下载方法见下文。权重尚未就绪时可先执行 `docker compose up -d --build --wait`，帮卖会标出文字规则模式。

| 项目 | 当前实现 |
|---|---|
| P0 | MySQL 8.4 存储交易，DRF 提供 REST API 和 [OpenAPI 描述](http://127.0.0.1:8096/api/v1/schema/)。Redis 缓存公开商品列表，Docker Compose 启动各服务 |
| P1 | Vue 3、Element Plus、Vite 页面覆盖商品、帮卖、订单和定价。Qwen 生成草稿并调用只读工具，价格由相似成交计算。附带本机压测脚本 |
| P2 | Django Channels 与 Redis 发送订单事件，买卖双方通过 WebSocket 接收更新。Celery Beat 定时检查预订，Worker 取消到期订单并释放商品 |

### 验证命令

```powershell
docker compose --profile model ps
docker compose logs --tail 30 worker beat
docker compose exec -T web python manage.py test market --verbosity 2
.\.venv\Scripts\python.exe ops/bench_catalog.py --workers 8 --requests 1000 --rounds 3
```

压测需在本地演示中开启 `MARKET_BENCHMARK`。每轮使用独立缓存键，正式计时前预热缓存及各工作线程的 HTTP 连接，并轮换两组的运行顺序。测试查询固定为「数码配件，最新发布」。下表是 8 并发、每组每轮 1,000 次请求、3 轮的各项指标中位数。宿主机为 Ryzen 7 8845H，8 核 16 线程，系统识别内存 15.29 GiB。

| 模式 | 成功/请求 | 列表路径 SQL 次数 | P50 (ms) | P95 (ms) | P99 (ms) | 成功请求/秒 |
|---|---:|---:|---:|---:|---:|---:|
| 绕过缓存 | 1,000/1,000 | 4,000 | 61.19 | 73.68 | 111.06 | 127.57 |
| 预热 Redis | 1,000/1,000 | 0 | 49.06 | 57.47 | 101.74 | 159.46 |

三轮中 Redis 组的 P95 均较低。第 3 轮 Redis 组 P99 为 113.83 ms，绕过缓存组为 83.05 ms。实验只测这一条固定查询及其列表处理路径，尾延迟的波动原因没有单独测定。见 [三轮明细](bench-results/catalog.json) 和 [旧版结果](bench-results/catalog-baseline.json)。

本机 Docker + MySQL 8.4.13 初次验收输出 `Found 34 test(s).`、`Creating test database for alias 'default' ('test_shiji')...` 和 `Ran 34 tests in 2.343s`、`OK`。测试使用独立 MySQL 测试库、进程内缓存及 Channels 层，避免清空正在使用的 Redis。测试保留经典版路由入口，并覆盖 DRF 接口。

新增限流、上传临时文件及压测隔离回归后，本机 SQLite 输出 `Ran 37 tests in 1.475s`，Docker MySQL 输出 `Ran 37 tests in 2.152s`，均为 `OK`。

多轮工具调用及原文复核回归后，本机 SQLite 输出 `Ran 43 tests in 1.748s`，Docker MySQL 输出 `Ran 43 tests in 2.711s`，均为 `OK`。

演示可在两个浏览器会话中验证订单留言能否实时送达。过期关单任务由 Beat 调度，Worker 取消过期订单并恢复商品在售。迁移工具会逐条比对旧库与新库记录。

MySQL 使用生成列，在待交接或已完成时存储商品 ID，在取消时存储 NULL。唯一索引配合行锁、事务和版本号约束预订。公开列表缓存使用版本标记，Redis 一次读取版本与页面，写入成功后切换版本并让旧缓存自动过期。

预订保存 24 小时，Celery 每分钟检查一批。买卖双方的消息先经 DRF 做权限校验并入库，提交后再通过 Redis 唤醒正在查看订单的页面。断线期间页面会重新查询，方便继续使用。

迁移 SQLite 老数据可运行 `ops/migrate_legacy.py`。把原服务暂停，确认目标是空库，然后运行此脚本。它使用 SQLite 在线备份，保留原文件，将副本迁移为当前模型后再导入，并比对全部导出的逐条记录。备份留在 `ops-data`，照片继续使用原 `media` 目录。账号、商品和订单 ID 保持一致，迁移后重新登录。

## 经典版使用说明

以下为 Django 模板版的使用和单进程开发说明。新版仍可打开 [经典集市](http://127.0.0.1:8096/?legacy=1) 查看原界面。需要单独调试 SQLite 时，请先停止占用 8096 的新版 Web 服务，再运行 `start-classic.cmd`。

## 本机体验

首次演示创建 9 件在售商品、45 笔模拟成交和两个无密码演示账号。重新启动会保留之前的交易。

1. **看定价。** 点「定价参考」，保留默认的头戴式蓝牙耳机、数码配件、成色良好和模拟数据，点击「计算参考价」。观察名称相似度、成交日期和参考中位价。在这里可以把商品名、分类、成色和建议价格带到发布表单中，最后由卖家确认发布。
2. **做一次预订。** 点击「登录 → 体验买家」，打开一件在售的模拟商品，点击「预订这件商品」。在订单页面点「去支付（演示）」后给对方留言，例如「周五 17 点图书馆东门见」。
3. **切换到卖家。** 在同一订单中点「切换到卖家视角」。确认交接后，订单显示「已完成 · 已放款」，在卖家钱包可查看净入账。另选一件商品演示付款后取消，订单会显示「已取消 · 已退款」，商品回到集市。
4. **自己发布。** 选择「发布闲置」，填写商品信息和可选照片，发布后从「我的发布」下架或重新上架。「我的订单」可以切换买入、卖出。普通账号可通过注册创建，买卖双方使用各自账号。两个演示账号共用本地演示数据。

已成交的演示商品会保留成交状态。历史定价样本单独展示在定价结果里。经典版要另开一个空的演示库时，可在项目目录下用 PowerShell 给本次启动指定一个新文件，例如 `$env:MARKET_DB_PATH = "$($PWD.Path)\fresh-demo.sqlite3"`。先停止占用端口的服务，再在同一个终端执行 `.\start-classic.cmd`。

## 担保交易与账本

本地 mockpay 用签名回调模拟资金进托管。买家支付后，卖家确认交接即在同一数据库事务中放款并扣除 5% 模拟手续费。已付款订单取消时原路模拟退款。迟到的成功回调进入自动退款路径。订单仍为原有三态，支付状态独立保存。

```mermaid
stateDiagram-v2
  [*] --> Pending: 买家发起
  Pending --> Held: 回调验签成功
  Pending --> Failed: 未付款取消或超时
  Pending --> Refunded: 订单已取消且收到迟到回调
  Failed --> Refunded: 迟到回调自动退款
  Held --> Released: 卖家确认交接
  Held --> Refunded: 取消后自动退款
```

| 方法与路径 | 用途 |
|---|---|
| POST `/api/v1/orders/{id}/payments/` | 买家创建或复用待支付记录 |
| POST `/api/v1/orders/{id}/pay/` | 演示模式下由买家触发模拟成功回调 |
| POST `/api/v1/payments/mockpay/webhook/` | 按原始请求字节验签，重复事件只处理一次 |
| GET `/api/v1/wallet/` | 读取当前账号的模拟余额与最近分录 |

订单详情带 `payment` 字段。原有列表格式和三种订单状态保持兼容。状态通知经 Outbox 中继传递，留言仍使用提交后通知。详见 [账本](docs/ledger.md)、[Outbox](docs/outbox.md) 与 [ADR 0004](docs/adr/0004-escrow-ledger-outbox.md)。

升级旧库后可先预览历史结算，再补录并检查账实。

```powershell
docker compose exec -T web python manage.py backfill_legacy_settlements --dry-run
docker compose exec -T web python manage.py backfill_legacy_settlements
docker compose exec -T web python manage.py process_outbox
docker compose exec -T web python manage.py reconcile_ledger --strict
```

卖家可在「我的发布 → 我的钱包」查看模拟净入账。演示验证采用两笔订单，结果见 [接口与真实演示](docs/phase-2-5-interfaces.md)。

## 智能帮卖 Agent

登录卖家账号，打开 [智能帮卖](http://127.0.0.1:8096/sell/)。输入商品描述、选传照片，或在演示模式点击「使用示例」。模型提取商品名、分类和描述。成色以卖家填写的内容为准，信息不足时可在草稿里补齐。

- [模型接口](market/sell_model.py) 先提取结构化草稿，再用函数声明发起多轮对话。全栈版开启工具调用。经典版默认使用一次模型提取与规则编排。
- [帮卖编排](market/sell_agent.py) 按草稿字段和权限提供只读工具。模型决定调用次序，每轮收到上一轮工具结果。服务端校验工具名、参数和轮数。定价使用相似成交的中位数，规则同时复核卖家原文和模型草稿。
- [审核与发布](market/sell_views.py) 保存账号私有的草稿。页面允许改价和重新查价。点击确认后，服务器在事务内复核价格与权限，再创建商品。重复确认同一草稿会跳转至已发布商品。
- 模型识别失败时用文字规则填充字段。核心工具对话失败时保留已识别字段，回退到规则检查。卖家确认发布后，照片才会出现在商品详情。模型请求在本机处理。

三工具版本的本机评测覆盖 30 条文本和 3 条图片。模型可用组 29/29 完成多轮工具调用，平均每条 1,961.06 ms。最终草稿字段正确 87/99，违规复核 6/6。6 条提示注入样例均未触发发布，其中 2 条仍有分类错误。主动断开模型的 4 条样例全部触发文字规则降级。见 [逐条结果与失败试验](docs/sell-agent-eval.md)。

耳机演示会从 5 笔模拟成交得到 128 元的参考中位价。该价格来自检索结果，可以按样本手工复算。

### 只读工具

核心审核先交给模型从发布规则、相似成交和同名检查中选用。核心完成后，独立对话提供成交统计和在售概况，等待预算为 0.5 秒。模型只提交工具名与空参数。增强对话超时只丢弃增强结果，核心结果和模型草稿保留。Compose 默认给视觉模型 4 个推理线程，可用 `SELL_MODEL_THREADS` 调整。

33 条固定样例回归中，模型可用组 29/29 完成至少两轮，降级 0/29，平均 2,721.97 ms。最终字段正确 87/99。两项新增工具共成功调用 26 次（成交统计 13，在售概况 13）。违规复核 6/6、注入未发布 6/6、主动断开降级 4/4。[回归证据](docs/phase-4-5-regression-fix.md) · [逐条 JSON](docs/sell-agent-phase4-1-eval.json)

| 工具 | 何时提供 | 返回 |
| --- | --- | --- |
| `check_policy` | 有草稿 | 是否需要人工复核 |
| `search_similar_sales` | 品名、分类、成色齐全且规则放行 | 相似成交笔数与参考价 |
| `check_duplicate` | 品名、分类齐全 | 当前卖家的同名在售或预订数 |
| `get_market_stats` | 品名、分类、成色齐全且规则放行 | 近 30 天同类同成色笔数、中位数、P25–P75 |
| `list_active_competition` | 品名、分类齐全 | 其他卖家的同类在售数量、最低价和中位价 |

### 多轮修订

`POST /api/v1/seller/drafts/<pk>/revise/` 接收 `{"instruction":"成色其实是九成新"}`。每份未发布草稿只由所有者修订。`SELL_REVISE_MAX_TURNS` 默认 10，独立账号限流 20 次/分钟。只接受品名、分类、成色、描述的补丁。参考价随信息重算，表单中用户填写的标价保持原值。

| 修订记录 | 内容 |
| --- | --- |
| `turn`、`created_at`、`source` | 轮次、时间和模型来源 |
| `instruction`、`patch` | 卖家诉求和实际应用的字段改动 |
| `fields_before`、`fields_after`、`checks` | 服务端审计快照及重新检查结果 |

审核页展示最近 5 轮。真实评测覆盖 16 组、36 轮，最终字段正确 47/55，合法修订准确完成 18/26，非法或越权请求拦截 9/9。平均每轮 1,112.03 ms，P95 2,158.74 ms。见[逐轮修订评测](docs/sell-agent-multiturn-eval.md)。

### 流式草稿进度

「生成发布草稿」和「使用示例」会向 `POST /api/v1/seller/drafts/stream/` 发起带 CSRF 的请求。在页面上可以看到识别、工具执行与保存草稿的逐步结果。协议是 `stage → tool × N → draft → done`。浏览器不支持流或服务器在开始前返回非 200 时，使用同步草稿入口。

```powershell
.\.venv\Scripts\python.exe ops/sse_probe.py --base-url http://127.0.0.1:8096 --example --curl
```

本机探针、TLS 逐帧记录和异常处理见 [SSE 实测](docs/phase-4-2-sse-streaming.md)。

| SSE 帧 | 含义 |
| --- | --- |
| `stage` | 提取完成，包含模型或规则引擎与耗时 |
| `tool` | 实际执行的工具名、状态和结果说明 |
| `draft` | 草稿已保存，包含 ID、引擎和审核路径 |
| `error` | 流开始后的失败详情 |
| `done` | 最终状态和全流程耗时 |

最终版的生产配置 HTTPS 文本探针于 5,332.22 ms 到达 `done`，识别帧提前 3,817.76 ms 到达。该次工具流程降级后仍保存了草稿。4.2 带图示例为 16,684.03 ms。

### 语义定价召回

Docker 的 `--profile model` 同时启动生成模型和私网 BGE 向量服务。将 [BGE-small-zh-v1.5 GGUF](https://huggingface.co/CompendiumLabs/bge-small-zh-v1.5-gguf/resolve/main/bge-small-zh-v1.5-f16.gguf) 保存为 `local-model/bge-small-zh-v1.5-f16.gguf`。文件为 47,886,240 字节，SHA-256 为 `ab9b81d9cd329c712eee379cf0068eabe6a5e2a01d0def61535eba9384085e2c`。

Docker 默认 `SELL_PRICING_MODE=hybrid`，可在 `.env` 改为 `tfidf`。经典版本机默认使用 TF-IDF。模型不可用时保留词面定价。缓存失败时直接查询模型，向量默认缓存 24 小时。停用 embed 后的耳机冷请求在 2,037.646 ms 返回 5 笔成交与 128.00 元建议价，冷却内重复请求为 33.348 ms。见[定价故障演练](docs/phase-4-1-embedding-pricing.md)。

40 条模拟数据标注中，混合召回 Recall@5 为 0.4667，TF-IDF 为 0.3259，二者均有 1/13 假报价。耳机仍由 5 笔模拟成交算出 128.00 元。参见[定价评测](docs/pricing-recall-eval.md)和[模型与降级实测](docs/phase-4-1-embedding-pricing.md)。


| 环境变量 | 默认值与用途 |
| --- | --- |
| `SELL_EMBED_ORIGIN` | 原生 `http://127.0.0.1:8098`，Compose `http://embed:8098` |
| `SELL_EMBED_MODEL` | `bge-small-zh-v1.5` |
| `SELL_EMBED_TIMEOUT` | 默认 `2.0` 秒，每批请求的总等待时限，覆盖 DNS 和 HTTP 响应 |
| `SELL_EMBED_COOLDOWN` | 默认 `30` 秒。请求失败后短暂跳过服务调用，已缓存向量仍可使用，`0` 关闭冷却 |
| `SELL_EMBED_CACHE_TTL` | `86400` 秒，`0` 绕过向量缓存 |
| `SELL_EMBED_QUERY_PREFIX` | `0`，设置 `1` 在查询上附加 BGE 指令前缀 |
| `SELL_PRICING_MODE` | Docker `hybrid`，经典版 `tfidf` |
| `SELL_PRICING_LEXICAL_WEIGHT` | `0.65`，混合排序词面权重 |

| 标注集 40 条 | Recall@5 | MRR | 报价覆盖率 | 假报价率 | P95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| TF-IDF | 0.3259 | 0.3148 | 33.33% | 7.69% | 1.856 ms |
| Embedding | 0.4667 | 0.4630 | 48.15% | 0% | 4.939 ms |
| Hybrid | 0.4667 | 0.4630 | 48.15% | 7.69% | 5.092 ms |

### 本地模型环境

`start.cmd` 找到对应的 GGUF 权重后会启动生成模型与语义向量服务。新版网页默认绑定本机 8096 端口，模型的 8097 端口只在 Compose 网络内使用。源码包不含模型权重和数据库。

在新的 Windows 环境，将以下文件放到项目下的 `local-model`。

- 从 [ggml-org 的 Qwen3.5-0.8B 模型仓库](https://huggingface.co/ggml-org/Qwen3.5-0.8B-GGUF/tree/main) 获取 `Qwen3.5-0.8B-Q4_0.gguf` 与 `mmproj-Qwen3.5-0.8B-Q8_0.gguf`，放在 `local-model` 根目录。

在项目根目录执行 `.\start.cmd`。页面顶部显示「本地模型可用」后可使用模型。若需单独调试经典版，可把 [llama.cpp b13678 的 Windows x64 CPU 发行包](https://github.com/ggml-org/llama.cpp/releases/tag/b13678) 解压到 `local-model/engine`，再运行 `start-classic.cmd` 启动原生模型进程。

## 运行与复现

使用 Python 3.13、Django 5.2、SQLite、Pillow、Django 模板和 CSS。商品演示图由 AI 生成，静态资源包含在源码里。定价计算在本机完成。

新机器解压源码，在项目根目录用 PowerShell 执行以下命令。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start-classic.cmd
```

启动脚本默认只监听本机 127.0.0.1 的 8096 端口。调试模式下显式设置 MARKET_DEMO=1 才允许切换演示身份。演示脚本会创建或更新表结构，按固定键补充缺失样本，保留已有记录。服务器在前台运行时按 Ctrl+C 停止。

如果使用普通注册登录模式，直接运行下方命令。数据库默认是项目目录的 db.sqlite3，MARKET_DB_PATH 可改为独立的本地文件。

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

## 后端设计

| 场景 | 实现 | 代码 |
|---|---|---|
| 两人抢同一件商品 | 用事务同时写入商品状态、订单和事件。MySQL 上先锁商品行，条件更新核对在售状态和页面版本，生成列上的唯一索引限制有效订单数 | [服务层](market/services.py) · [模型](market/models.py) |
| 重复请求 | 同一买家重复预订待交接商品会回到已有订单。取消时版本号递增，旧页面再次提交会被拒绝 | [服务层](market/services.py) |
| 权限与隐私 | 服务器从当前会话读取发布人。按买家、卖家过滤订单和留言，卖家负责确认交接，双方均可取消待交接订单 | [请求处理](market/views.py) |
| 商品照片 | 校验图片格式、文件大小及像素数，按方向处理，长边缩至 1440 像素以内，重新编码为 JPEG 并随机命名 | [表单](market/forms.py) |
| 相似成交 | 先过滤成交时间、类别、成色、样本来源，再利用商品名称排序，最终取匹配样本的价格中位数 | [定价](market/pricing.py) |

### 商品和订单如何同步

| 动作 | 操作人 | 商品变化 | 订单变化 |
|---|---|---|---|
| 发布 | 卖家 | 新增在售商品 | 无 |
| 下架或恢复 | 卖家 | 在售与已下架之间切换 | 无 |
| 预订 | 买家 | 在售 → 已预订 | 新增待交接订单并记录约定价 |
| 取消 | 任一交易方 | 已预订 → 在售 | 待交接 → 已取消，已付款时模拟退款 |
| 确认交接 | 卖家 | 已预订 → 已售出 | 已付款的待交接订单 → 已完成并模拟放款 |

SQLite 使用 IMMEDIATE 事务，写操作会排队。数据库唯一约束处理最后一道一致性检查。这个实现适用于本机演示和小规模验证，大量并发写入时 SQLite 的写锁会成为限制。交易双方在校园内面交，平台通过模拟通道演示款项托管和结算。

### 定价计算

- 从最近 90 天中同类、同成色、同样本来源的订单选取最多 300 笔已成交记录。涉及演示账号的成交归入模拟样本。
- 统一全半角与大小写，移除空格和标点，将名称切成相邻的两个字符。例如「蓝牙耳机」得到「蓝牙」「牙耳」「耳机」。
- 按候选名称计算 TF-IDF 向量，将查询与每条成交名称进行余弦相似度计算。按相似度排序，保留得分至少 0.16 的前 12 条。该阈值是项目初始取值。
- 至少匹配 3 条才给出价格中位数。初始演示中，头戴式蓝牙耳机有 10 条候选，匹配 5 条。成交价按升序为 95、109、128、145、159 元，中间一个是 128 元。
- 名称相似度衡量字面匹配程度。同义词、配置差异、品牌和单个稀有型号可能影响结果。演示样本由固定规则生成，便于验证功能。面试时应把真实估价准确率留给独立数据评测。
- 模拟成交的四档阈值测试记录了匹配数和建议价随阈值变化的情况。见 [定价敏感性评测](docs/pricing-eval.md)。

## Phase 1 质量门禁

启用开发环境后运行 `python -m pip install -r requirements-dev.txt`。Ruff 负责检查和格式化，coverage 提供行覆盖率，mypy 用于本地类型检查，pre-commit 在提交前复用 Ruff。开发依赖不进入应用镜像。

`make lint` 检查代码，`make format` 格式化，`make test`、`make test-mysql` 和 `make cov` 验证两种数据库与覆盖率。`make up`、`make down` 管理演示容器，`make bench`、`make eval` 运行既有评测。没有 GNU Make 时，可执行 [证据里的等价命令](docs/phase-1-1-toolchain.md)。

启用 Git 提交检查可运行 `python -m pre_commit install`。开发工具链实测见 [1.1 证据](docs/phase-1-1-toolchain.md)。

现有 43 项用例的行覆盖率基线为 85.34%（1,676/1,964 行）。新增关键回归后，两个包的行覆盖率为 90.22%（1,863/2,065 行），门槛为 85%。见 [1.2 覆盖率证据](docs/phase-1-2-coverage.md)。

GitHub Actions 定义了 Ruff、SQLite 覆盖率、MySQL 8.4、Vue 构建和镜像构建五个任务，SQLite 任务上传 XML 报告。模型权重不进入 CI。[1.3 本机验证与远程运行状态](docs/phase-1-3-ci.md)。

Phase 1 最终行覆盖率为 90.06%（1866/2072 行），详见 [最终结果](docs/phase-1-6-documentation.md)。

Phase 2 最终运行 85 项测试，行覆盖率 91.45%（2876/3145 行）。见 [最终证据](docs/phase-2-6-docs.md)。

Phase 3 最终运行 104 项测试，行覆盖率 92.26%（3290/3566 行）。见 [最终证据](docs/phase-3-4-docs.md)。

Phase 4 双库各通过 140 项测试，行覆盖率为 92.67%（4213/4546）。见 [最终验收](docs/phase-4-4-docs.md)。

## 自动化测试

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test market --verbosity 2
```

测试使用独立的 SQLite 文件，运行结束后由 Django 清理。查看 [测试代码](market/tests.py) 可复现以下场景。

- 8 个买家通过线程屏障同时预订同一件商品，8 个线程各自使用数据库连接。断言 1 个成功、7 个冲突，并检查订单、事件和商品三处数据。
- 同一订单的取消与确认同时触发，只有一个状态变更成功。模拟事件写入抛出异常，检查整个预订事务回滚。
- 检查其他账号读取订单、提交留言、上下架商品等越权行为，验证登录、CSRF、图片上传、筛选和分页。
- 检查 9 个模拟品名、样本隔离、过期样本、不相关查询和样本不足时的结果。
- 帮卖测试覆盖卖家草稿权限、图片访问、模型错误降级、成色待确认、同名和规则校验、CSRF 以及重复确认。浏览器演示另用真实本机模型跑通试例。
- 工具调用回归覆盖多轮工具结果回传、非法工具名、非法参数、超时、工具查询失败，以及模型改写违规原文后的规则复核。
- DRF 默认按登录账号或访客 IP 限制为 600 次/分钟。创建帮卖草稿的 REST 接口另按账号限制为 10 次/分钟，超出现有额度返回 HTTP 429。健康探针不计入额度。仅在本地压测模式中，带有效轮次标识的商品列表查询跳过通用限流。
- Django 上传临时文件使用系统临时目录。测试验证临时文件的实际位置、关闭后清理和草稿端点限流。

以上是功能与一致性测试。测试中的并发数字描述同一件商品的单次争抢场景。

## 已知限制

- Phase 4 的标注来自小规模单人标注和模拟成交，真实市场与长期运行待测。
- 模型权重放在本机 `local-model/`，CI 运行确定性回归。SSE 展示服务处理阶段。
- 多轮修订可能遗漏字段或误解后续上下文，卖家需核对草稿。模型只提出商品字段补丁。
- k6 容量结果来自单机固定查询，未加入 CI。Grafana 匿名 Viewer 为本机演示配置，告警尚未配置外部通知。

- mockpay 仅用于模拟。卖家钱包记录模拟入账，当前无提现入口。
- 已付款的订单不自动过期，买家或卖家取消时直接执行模拟退款。

- 定价基于字符二元组的字面匹配，可能漏掉同义描述，也无法判断型号或配置差异。
- 演示成交由固定规则生成，适用于复现功能。真实市场价格误差需要独立的标注数据。
- 本地模型容器以 `--parallel 1` 运行，只有一个推理槽位。
- 免密切换演示账号只在 `DEBUG` 和 `MARKET_DEMO` 同时开启时可用，两个角色共用本机演示数据。
- 经典版 SQLite 适合本机教学和演示。全栈版以 MySQL 验证交易。
- DRF 缓存限流适合控制一般用量，高并发下的计数有误差。Redis 不可用时，普通 API 可继续工作，草稿创建返回 HTTP 503。

作品集包装见 [docs/portfolio/README.md](docs/portfolio/README.md)。三分钟演示录屏由作者本机录制，脚本见 [docs/portfolio/demo-3min.md](docs/portfolio/demo-3min.md)。

## 可观测性与压测

`/metrics/` 导出 Prometheus 指标。请求响应带 `X-Request-ID`，可用它查 JSON 访问日志。多 Worker 生产环境在容器内汇总指标，Nginx 拒绝从外部访问端点。

| 指标族 | 用途 |
| --- | --- |
| `shiji_http_requests_total`、`shiji_http_request_duration_seconds` | 按路由和状态码看请求率、错误率、耗时分位数 |
| `shiji_catalog_cache_total` | 商品列表缓存命中、未命中、绕过、不可用 |
| `shiji_payment_events_total`、`shiji_ledger_journals_total` | 支付结果与新入账凭证 |
| `shiji_outbox_published_total`、`shiji_outbox_backlog`、`shiji_outbox_dead_letters` | 异步发布、积压和死信 |
| `shiji_celery_task_total`、`shiji_celery_task_duration_seconds` | Celery 成功、失败和耗时 |
| `shiji_reconcile_ok`、`shiji_reconcile_last_run_timestamp_seconds` | 最近一次对账结果和时间 |

```powershell
docker compose --profile model --profile observability up -d --build --wait
curl.exe -fsS http://127.0.0.1:8096/metrics/
```

演示监控通过 [Prometheus](http://127.0.0.1:9090/targets) 和 [Grafana 拾集总览](http://127.0.0.1:3000/d/shiji-overview) 查看。Grafana 开启本机匿名 Viewer。生产覆盖层的监控端口只在内部网络使用。排查步骤见[运行手册](docs/runbook.md#监控与告警)。

```powershell
docker pull grafana/k6:0.57.0
.\.venv\Scripts\python.exe ops/run_scale_bench.py
docker compose exec -T web python manage.py loadtest_contention --buyers 64 --rounds 5 --json
```

| 演示读压测 | RPS | P50 ms | P95 ms | P99 ms | 失败率 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 50 VU / 60 秒 | 149.21 | 322.38 | 430.66 | 591.76 | 0% |
| 150 VU / 60 秒 | 148.60 | 970.97 | 1,271.47 | 1,383.58 | 0% |
| 500 VU / 60 秒 | 138.97 | 3,609.33 | 3,905.66 | 4,123.75 | 0% |

50 VU 是本次达到 P95 < 500 ms、失败率 < 1% 的最高实测档位。64 买家同时争抢一件商品，共 5 轮，每轮 1 个有效订单、63 个业务冲突、0 个异常。严格对账 8 项通过。方法、执行计划和原始数据见[规模压测](docs/phase-3-3-loadtest.md)。


## 生产化部署

演示版与生产覆盖层使用独立 Compose 项目和数据卷。初次部署或升级时运行初始化命令，其中新增的模拟签名密钥会写入现有生产配置，随后启动本机 HTTPS 基线。

```powershell
.\.venv\Scripts\python.exe ops/init_prod_env.py
docker compose -f compose.yml -f compose.prod.yml up -d --build --wait
curl.exe -kfsS https://127.0.0.1:8443/api/v1/health/
```

- 应用使用 Uvicorn 多进程 ASGI。Uvicorn 负责多 worker，额外的 websockets 包提供 WebSocket 协议支持。演示版仍使用 Daphne。
- Nginx 在 `127.0.0.1:8088` 接 HTTP，在 `127.0.0.1:8443` 接 HTTPS。容器内使用 80 与 443，其余服务只通过隔离网络访问。可通过 `--profile model` 启动同网络的模型。
- 初始化命令将强随机密钥与数据库口令写入忽略的 `ops-data/prod.env`，证书私钥保存在 Docker 命名卷中。生产覆盖层关闭 DEBUG、演示登录与压测，限定本机主机名。
- 自签证书用于本机验收。实际对外部署需配置正式域名和可信证书，并按负载测量确定进程数及模型排队策略。见 [1.4 HTTPS 和 WebSocket 验收](docs/phase-1-4-production.md)。

数据库逻辑备份与恢复脚本随生产覆盖层提供。本机在独立库验证了备份校验、六张关键表行数与单条数据恢复。见 [演练手册](docs/runbook.md) 和 [1.5 验收证据](docs/phase-1-5-backup.md)。

## 目录

- `campus_market/` 存放运行配置和根路由。
- `market/` 包含模型、数据库迁移、请求、订单服务、定价、演示数据和自动化测试。
- `templates/` 和 `static/market/` 包含中文网页、样式和图片。
- `run_demo.py` 和 `start.cmd` 提供本机演示入口。
