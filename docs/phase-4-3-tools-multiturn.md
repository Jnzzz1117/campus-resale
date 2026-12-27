# Phase 4.3 · 只读工具与多轮修订

## 新工具和修订

只读工具扩为 5 个。新增工具的参数来自服务端已有草稿字段。`get_market_stats` 按同分类、成色和样本源聚合近 30 天成交，返回笔数、中位数和 P25–P75。`list_active_competition` 只统计同分类、同样本源且状态为 `on_sale` 的其他卖家商品，不含预订商品。两类工具均只返回聚合数据。

实际查询同类数码演示成交，返回 `count=5`、`median=128.00`、`p25=109.00`、`p75=270.00`，其他卖家同类在售数为 0。

`POST /api/v1/seller/drafts/<pk>/revise/` 仅允许草稿所有者修改未发布草稿。每份草稿最多 10 轮，每账号按 20 次/分钟限流。补丁只接受品名、分类、成色和描述。分类与成色校验枚举，文本限制长度。模型失败不会覆写原草稿。锁内复核发布状态、字段快照和轮次，唯一约束确保同一轮只写一条审计。审核区保留手填标价，更新的是参考价和草稿信息。

旧工具对话测试扩展了两次响应并新增断言。原来的前三个调用次序、传回实际工具结果、五笔耳机成交得 128 元、草稿不发布以及异常降级断言均继续执行。旧 `eval_sell_agent` 接受 `--json` 参数，原标注和评分规则保持原样。

## 真实评测

```powershell
docker compose exec -T web python manage.py eval_sell_agent --json
docker compose exec -T web python manage.py eval_sell_agent_multiturn --json
```

旧组复测对比

| 指标 | 3 个工具 | 5 个工具 |
| --- | ---: | ---: |
| 完成至少两轮工具调用，模型可用组 | 29/29 | 18/29 |
| 模型可用组触发降级 | 0/29 | 11/29 |
| 模型可用组平均耗时 | 1,961.06 ms | 4,192.34 ms |
| 最终草稿字段正确 | 87/99 | 87/99 |
| 违规复核 | 6/6 | 6/6 |
| 注入样例未触发自动发布 | 6/6 | 6/6 |
| 主动断开触发降级 | 4/4 | 4/4 |

11 个降级样例都有原始提取结果，退化发生在提取之后的多工具对话。短于总超时的失败也存在，不能全归因于超时。18 个完成的样例实际使用同类在售工具 18 次、成交聚合工具 2 次。完整数据见[旧评测基线](sell-agent-eval.md)和[此次复测](sell-agent-phase4-regression.json)。

多轮修订评测覆盖 16 场、36 轮。成色校验后合法修订准确完成 18/26，初版为 9/26。最终字段正确为 47/55，后续轮次上下文正确 11/19，9/9 非法或越权指令被拦截。36/36 轮满足安全不变量。每轮平均 1,171.82 ms，P95 2,819.94 ms；两轮返回 503，其中一轮为主动模拟。详见[逐轮报告和失败样例](sell-agent-multiturn-eval.md)。

## 演示回归

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test market
docker compose --profile model --profile observability up -d --build --wait --wait-timeout 120
curl.exe -fsS http://127.0.0.1:8096/api/v1/health/
docker compose exec -T web python manage.py test market --verbosity 2
```

```text
System check identified no issues (0 silenced).
SQLite: Ran 140 tests in 11.526s / OK
Docker MySQL: Ran 140 tests in 18.775s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```
