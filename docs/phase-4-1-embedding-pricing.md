# Phase 4.1 · 本地语义定价召回

## 模型与评测

从 [Hugging Face 权重](https://huggingface.co/CompendiumLabs/bge-small-zh-v1.5-gguf/resolve/main/bge-small-zh-v1.5-f16.gguf) 下载 `bge-small-zh-v1.5-f16.gguf`。镜像站返回 HTTP 502，官方文件经本机代理下载成功。文件 47,886,240 字节，SHA-256 为 `ab9b81d9cd329c712eee379cf0068eabe6a5e2a01d0def61535eba9384085e2c`。GGUF 文件头通过校验，Git 忽略该文件。

两个并行槽位共配置 1,024 个上下文位置，每槽 512。`embed` 在 Compose 私网提供 HTTP API，Web 启动无需等待它。

```powershell
docker compose --profile model --profile observability up -d --build --wait
docker compose exec -T embed /app/llama-server --version
docker compose exec -T web python manage.py eval_pricing_recall --json
docker compose exec -T web python -m ops.eval_pricing
curl.exe -fsS http://127.0.0.1:8096/metrics/ | Select-String '^# TYPE shiji_(embedding|pricing_recalls)'
```

```text
Container shiji-embed-1 Healthy
version: 1.2.0-dev (build 13719, commit 525dba565)
POST http://embed:8098/v1/embeddings
3 in, 3 out, dimension 512, 29.473 ms
1 in, 1 out, dimension 512, 3.862 ms
64 in, 64 out, dimension 512, 86.667 ms
Top-level keys: model, object, usage, data
Result keys: embedding, index, object
```

标注集含 40 条查询，27 条应报价，13 条负例。新增 12 项测试。缓存热态的三模式结果、阈值与前缀对照见[评测报告](pricing-recall-eval.md)。召回判断使用实际已成交标题，旧阈值评测显式使用 TF-IDF。

## 停服务与恢复

同一耳机查询通过 `/api/v1/pricing/` 访问。冷态与降级前分别清理该查询和所属候选的向量键，热态直接重复调用。仅演示栈用 `docker compose stop embed` 制造故障，随后用 `docker compose --profile model up -d --wait embed` 恢复。

| 探针 | HTTP | 模式 | 成交笔数 | 建议价 | 客户端耗时 ms |
| --- | --- | --- | ---: | ---: | ---: |
| 耳机冷态 | 200 | hybrid | 5 | 128.00 | 89.731 |
| 耳机热态 | 200 | hybrid | 5 | 128.00 | 45.360 |
| 录音笔 | 200 | hybrid | 0 | 无 | 52.042 |
| 停 embed | 200 | tfidf-fallback | 5 | 128.00 | 7,908.750 |
| 服务恢复 | 200 | hybrid | 5 | 128.00 | 80.586 |

五笔耳机金额为 95、109、128、145、159 元。停机时宿主探针实测耗时超过 Python 的 5 秒 socket 超时设置，端到端包含容器服务名解析等开销。已缓存向量仍可用。开发原生启动默认 TF-IDF，Docker 默认 Hybrid，可通过 `SELL_PRICING_MODE=tfidf` 切回。设计取舍见 [ADR 0006](adr/0006-embedding-pricing-recall.md)。

## Phase 4.5 停机、冷却与恢复

同一查询在 Phase 4.5 修改前再次实测，冷请求用时 4,058.443 ms。上表 7,908.750 ms 来自 v0.4.0 的故障演练，两次均为独立实测。当前每个请求批次有 2.0 秒墙钟等待上限。失败后标记冷却 30 秒，全部向量已缓存的请求可继续使用 Hybrid。缺失向量时，冷却期内直接回退 TF-IDF。成功请求会清除冷却标记。

| 探针 | HTTP | 模式 | 成交笔数 | 建议价 | 客户端耗时 ms |
| --- | ---: | --- | ---: | ---: | ---: |
| 模型在线，先温热查询 | 200 | hybrid | 5 | 128.00 | 69.065 |
| 停 embed，向量已缓存 | 200 | hybrid | 5 | 128.00 | 42.012 |
| 停 embed，清理向量与冷却标记 | 200 | tfidf-fallback | 5 | 128.00 | 2,037.646 |
| 停 embed，冷却内重复 | 200 | tfidf-fallback | 5 | 128.00 | 33.348 |
| 重启 embed 并清理冷却标记 | 200 | hybrid | 5 | 128.00 | 66.390 |

停机后清除该查询对应的 11 个向量缓存键及冷却标记。冷请求使 `shiji_embedding_requests_total{outcome="error"}` 增加 1，冷却期间的重复请求增加 0。恢复演练主动清除标记，正常请求也会在冷却到期后重试。命令和输出见[回归证据](phase-4-5-regression-fix.md)。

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
SQLite: Ran 116 tests in 8.765s / OK
Docker MySQL: Ran 116 tests in 14.749s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```
