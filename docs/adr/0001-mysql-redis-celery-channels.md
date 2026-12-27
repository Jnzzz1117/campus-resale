# ADR 0001 采用 MySQL、Redis、Celery 和 Channels

**状态**　采纳

## 背景

单件预订需要在并发买家之间保证一致性。订单关闭和留言要及时通知在线参与者，超时处置则需独立于 HTTP 请求运行。

## 决策

MySQL 持久化用户、商品、订单与事件，通过事务、行锁和唯一索引保护有效预订。Redis 保存可重建的列表缓存，并用独立逻辑库承载 Celery 的 Broker。Channels 使用 Redis 通道层，让独立 Web 与 Worker 进程能发出同一订单组事件。Celery Beat 定时投递，Worker 通过订单服务完成幂等关单。

## 后果

SQLite 继续作为本机开发入口。真实 MySQL 回归用于检查数据库差异。消息推送可丢失，订单最终状态由 MySQL 提供，页面重连时主动读取。Compose 当前使用单实例 MySQL 和 Redis，需要配套备份、监控与恢复流程。
