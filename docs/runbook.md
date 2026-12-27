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
