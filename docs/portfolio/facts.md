# 作品集数字速查

数字取自已有实测或当前本机运行，可沿证据路径复核。

<!-- FACTS:START -->
| 数值（原文写法） | 含义 / 口径 | 证据文件（仓库相对路径） |
| --- | --- | --- |
| 9 | 演示 Compose 服务数 | docs/phase-5-1-architecture.md |
| 11 | 生产覆盖层服务数，含初始化任务 | docs/phase-5-1-architecture.md |
| 10 | 生产长驻容器数 | docs/phase-5-1-architecture.md |
| 18 族 | Web 导出的 shiji 指标 | docs/phase-5-1-architecture.md |
| 5 条告警 | Prometheus 当前加载的规则 | docs/phase-5-1-architecture.md |
| 13 个面板 | Grafana 总览 | docs/phase-5-1-architecture.md |
| 512 | 向量维度 | docs/phase-4-1-embedding-pricing.md |
| 8 PASS | 严格对账通过项 | docs/phase-4-5-regression-fix.md |
| 40 条 | 模拟演示库的标注查询 | docs/pricing-recall-eval.md |
| 50 VU | 达延迟及错误率门槛的最高实测档位 | docs/phase-3-3-loadtest.md |
<!-- FACTS:END -->

## 演示口径

- 耳机成色为 `good` 时，命中 5 笔模拟成交，金额 95、109、128、145、159 元，建议价 128.00 元。改成色后按新条件重新估价。[当前演示栈验收](../phase-5-2-demo-script.md)
- SQLite 和 Docker MySQL 各 149 项测试通过，本机行覆盖率 92.83%。[v0.4.1 实测](../phase-4-5-regression-fix.md)
