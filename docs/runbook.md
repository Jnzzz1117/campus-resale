# MySQL 备份与恢复手册

组合 `compose.yml` 和 `compose.prod.yml` 后，MySQL 容器在 `/backups` 挂载 D 盘项目的 `ops-data/backups`。备份包含数据库表数据、逐表行数与 SHA-256 清单。媒体文件位于独立卷，需要按部署的媒体保留策略单独备份。

## 备份

```powershell
docker compose -f compose.yml -f compose.prod.yml exec -T db sh /ops/backup_mysql.sh
```

备份使用 `mysqldump --single-transaction --quick`。关键表计数从备份快照中的单行 INSERT 统计。等待完整清单生成后再复制三个同名文件。备份过程可并行业务写入，执行期间避免变更数据库结构。限制备份文件访问范围，勿提交到 Git。

## 恢复

优先恢复至预先创建的独立验证库。恢复前校验 SQL 与计数文件完整性，恢复后逐表比对行数。脚本参数为备份名、目标库、`--confirm` 和同名目标库。目标库必须已经存在。同名表会被备份中的定义替换；校验失败时不要再次开放业务流量。

```powershell
docker compose -f compose.yml -f compose.prod.yml exec -T db sh /ops/restore_mysql.sh BACKUP_NAME TARGET_DB --confirm TARGET_DB
```

如需覆盖业务库，先为目标库单独做备份。暂停 Web、Worker、Beat 及其他写入方后执行恢复，确认行数和抽样业务数据，再启动写入和检查 HTTPS 健康接口。SHA-256 用于检测文件损坏，仅从受控备份目录恢复。

## 本机恢复演练

在独立生产 Compose 中创建合成用户、商品、订单、事件、留言和草稿；备份后恢复到独立 MySQL 库 `shiji_restore_a8666fd04b`。只修改演练库的商品标题，再用同一备份复原。最后清理源库的临时样例，保留 D 盘备份和恢复库便于检查。

```powershell
docker compose -f compose.yml -f compose.prod.yml exec -T db sh /ops/backup_mysql.sh
docker compose -f compose.yml -f compose.prod.yml exec -T db sh /ops/restore_mysql.sh shiji-20261227T072008Z-9BNgHd shiji_restore_a8666fd04b --confirm shiji_restore_a8666fd04b
```

两个 restore 命令之间在演练库执行以下 SQL，恢复前后读取相同主键。

```sql
SELECT id, title, state FROM shiji_restore_a8666fd04b.market_listing WHERE id = 2;
UPDATE shiji_restore_a8666fd04b.market_listing SET title = 'phase1-backup-damaged' WHERE id = 2;
SELECT id, title, state FROM shiji_restore_a8666fd04b.market_listing WHERE id = 2;
```

```text
Backup: shiji-20261227T072008Z-9BNgHd
Checksum verified: shiji-20261227T072008Z-9BNgHd
Restored database: shiji_restore_a8666fd04b
Before:   2  phase1-backup-original  reserved
Damaged:  2  phase1-backup-damaged   reserved
Restored: 2  phase1-backup-original  reserved
```

| 关键表 | 备份 | 初次恢复 | 修改后恢复 |
|---|---:|---:|---:|
| auth_user | 2 | 2 | 2 |
| market_listing | 1 | 1 | 1 |
| market_order | 1 | 1 | 1 |
| market_orderevent | 1 | 1 | 1 |
| market_ordernote | 1 | 1 | 1 |
| market_sellingdraft | 1 | 1 | 1 |

演练结束，生产覆盖层的 HTTPS 健康接口返回 `{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}`。

## 监控与告警

在演示栈运行 `docker compose --profile model --profile observability up -d --wait`。
Prometheus 和 Grafana 分别绑定本机的 9090、3000 端口。生产覆盖层保留容器网络内抓取，Nginx 拒绝外部指标请求。

| 指标 | 排查用途 |
| --- | --- |
| `shiji_http_requests_total`、`shiji_http_request_duration_seconds` | 按命名视图看请求量、状态码与耗时 |
| `shiji_catalog_cache_total` | 区分命中、未命中、绕过、缓存不可用 |
| `shiji_payment_events_total`、`shiji_ledger_journals_total` | 对照支付处理结果与新入账凭证 |
| `shiji_outbox_published_total`、`shiji_outbox_backlog`、`shiji_outbox_dead_letters` | 检查投递速率、待重试队列与死信 |
| `shiji_celery_task_total`、`shiji_celery_task_duration_seconds` | 检查已知任务的成功、失败与耗时 |
| `shiji_reconcile_ok`、`shiji_reconcile_last_run_timestamp_seconds` | 查看最近一次对账是否通过及完成时间 |

| 告警 | 触发条件 |
| --- | --- |
| `ShijiOutboxBacklog` | 待投递事件 > 100，持续 2 分钟 |
| `ShijiOutboxDeadLetters` | 死信数 > 0 |
| `ShijiReconcileFailed` | 已有对账记录，最近一次失败 |
| `ShijiHighHttp5xx` | 过去 5 分钟的 5xx 比例 > 1% |
| `ShijiReconcileStale` | 已有对账记录，距最近执行 > 25 小时 |

1. **Outbox 积压**。先看 `docker compose logs --tail 100 worker` 是否持续运行投递任务，再运行 `docker compose exec -T redis redis-cli ping`。结合死信与发布速率定位积压，修复后查看 backlog 是否下降。
2. **对账失败**。运行 `docker compose exec -T web python manage.py reconcile_ledger --json`，按失败检查项核对订单、支付与凭证。保留失败输出作为调查依据，由业务流程处理异常。
3. **5xx 升高**。从失败响应取得 `X-Request-ID`，运行 `docker compose logs --since 10m web | Select-String -SimpleMatch '<request-id>'`。结合 JSON 的 `path`、`status`、`duration_ms` 与异常记录定位请求。请求号用于日志检索，指标按命名视图聚合。

定时对账第一次完成后，失败和过期规则才开始判断。访问 `/api/v1/targets` 单独检查采集端点。当前规则状态可在 Prometheus 查看，外部通知渠道未配置。验收见[监控栈实测](phase-3-2-monitoring.md)。

如果开启 `MARKET_METRICS_TOKEN`，为 Web scrape job 增加 `authorization.type: Bearer` 与 `authorization.credentials_file`，通过容器秘密文件提供相同凭据。配置 `WORKER_METRICS_PORT` 时同步修改 Worker scrape target。

## AI 帮卖降级与恢复

1. 检查 `docker compose --profile model ps embed model web`。模型日志只需查看启动状态、读取模型失败或超时信息。
2. 用标准库从 Web 容器访问私网向量服务。`docker compose exec -T web python -c "import urllib.request,json; q=urllib.request.Request('http://embed:8098/v1/embeddings',data=json.dumps(dict(input=['探针'])).encode(),headers={'Content-Type':'application/json'}); print(len(json.load(urllib.request.urlopen(q,timeout=15))['data'][0]['embedding']))"`。正常为 512。
3. 用 `docker compose --profile model up -d --wait embed` 恢复向量服务。之后的新缓存未命中会自动重新请求模型。`shiji_embedding_requests_total{outcome="error"}` 和 `shiji_pricing_recalls_total{mode="tfidf-fallback"}` 可区分请求失败和降级。每批向量请求默认最多等待 2.0 秒，涵盖服务名解析与 HTTP 请求。失败后 Redis 标记冷却 30 秒，未缓存的查询直接用 TF-IDF，已缓存向量继续使用。恢复后可等待冷却到期，或清除 `shiji:1:shiji:embed:down:v1` 键以立即验证。
4. 排查旧向量时，先用 `docker compose exec -T redis redis-cli -n 1 --scan --pattern 'shiji:1:shiji:embed:v1:*'` 查看向量键。只需清理某条向量时，按确认的完整键运行 `docker compose exec -T redis redis-cli -n 1 UNLINK <完整向量键>`。保留交易、会话、列表缓存和限流键。
5. 生成模型不可用时，草稿会显示文字规则来源，缺字段在审核页补齐。修订 503 可结合 `X-Request-ID` 和 `shiji_sell_revisions_total{outcome="failed"}` 核对，已保存草稿可以重新打开。429 请检查修订账号额度，409 请先刷新草稿。

在 [拾集 Grafana 总览](http://127.0.0.1:3000/d/shiji-overview) 底部查看「帮卖草稿 P95」「只读工具调用速率」「向量查询 P95 与定价模式」。告警与采集入口沿用已有配置。
