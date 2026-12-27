# Phase 4.2 · SSE 流式草稿

## 协议与实现

草稿 POST 在普通 DRF 路径完成认证、CSRF、限流与表单校验。成功后才切到 SSE，允许客户端使用 `Accept: text/event-stream`。第一次实测遇到 406，修正 SSE 端点的内容协商后，成功流与流前 JSON 错误均有回归覆盖。

| 事件 | 负载字段 | 发出时机 |
| --- | --- | --- |
| `stage` | `stage,status,engine,ms,detail` | 模型提取或文字规则完成 |
| `tool` | `name,label,ok,ms,detail` | 只读工具实际执行后 |
| `draft` | `id,engine,next` | 草稿保存后 |
| `error` | `code,message` | 开始后的错误 |
| `done` | `ok,total_ms` | 流结束 |

空闲每 15 秒送 `: ping`。网页用原生 fetch 对 POST 响应解码。运行条件与回退策略见 [ADR 0007](adr/0007-sse-draft-streaming.md)。

## 实跑命令

```powershell
.\.venv\Scripts\python.exe manage.py test market.test_streaming
Push-Location frontend
npm.cmd run build
node --test tests/sse.test.mjs
Pop-Location
.\.venv\Scripts\python.exe ops/sse_probe.py --base-url http://127.0.0.1:8096 --example --curl --min-gap-ms 20
docker compose exec -T web python ops/sse_probe.py --base-url http://127.0.0.1:8000
.\.venv\Scripts\python.exe ops/sse_probe.py --base-url https://127.0.0.1:8443 --username phase4-sse-proof --ca-file <证书路径> --curl --min-gap-ms 20
```

探针使用登录会话和 CSRF，`--curl` 内部运行 `curl -fsSN`。TLS 演练使用生产 Nginx 配置和双 Uvicorn Worker、临时 SQLite、随机的测试登录密码，以及同一台主机的真实生成模型。演练期间由隔离实例短时接管 8443，结束后回收容器和临时卷并恢复原 HTTPS 服务。演练草稿未写入生产库。

| 实测路径 | HTTP | 识别帧到达 | 只读工具帧各到达 | done 到达 | done.total_ms |
| --- | ---: | ---: | --- | ---: | ---: |
| 演示 `/stream/` 示例图 Curl | 200 | 11,369.35 ms | 14,338.98 / 15,442.93 / 16,670.62 ms | 16,684.03 ms | 16,621 ms |
| 演示容器入口文字探针 | 200 | 3,430.06 ms | 3,822.46 / 4,232.21 / 4,615.61 ms | 4,622.63 ms | 4,611 ms |
| 生产配置 HTTPS 8443 文字 Curl | 200 | 1,297.34 ms | 1,617.62 / 2,015.33 / 2,359.42 ms | 2,365.24 ms | 2,304 ms |

```text
HTTP/1.1 200 OK
t=1297.34ms gap=1297.34ms stage {"stage": "extract", "status": "done", "engine": "model", "ms": 1235, "detail": "由本地视觉模型整理商品字段，等待卖家核对。"}
t=1617.62ms gap=320.27ms tool {"name": "check_policy", "label": "发布规则检查", "ok": true, "ms": 0, "detail": "通过基础关键词检查。"}
t=2365.16ms gap=5.74ms draft {"id": 1, "engine": "model", "next": "/sell/1/"}
t=2365.24ms gap=0.07ms done {"ok": true, "total_ms": 2304}
```

Nginx 上首次 `stage` 比 `done` 早 1,067.90 ms。两次文字探针、一次图片探针均超过 2 秒，未进行系统化负载测量。9 项流测试和 5 项 Node 测试全部通过，Vite 构建耗时 5.13 秒。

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
SQLite: Ran 125 tests in 10.207s / OK
Docker MySQL: Ran 125 tests in 15.615s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```
