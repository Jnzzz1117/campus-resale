# 1.4 生产化验收

本机 Docker Compose v5.8.1 使用隔离项目 `shiji-prod`，产线基线只由 Nginx 映射 8088/8443。8080 在本机无法绑定，改用 8088，容器内仍为 80 → 443。模型的权重以只读挂载使用。证书由一次性容器生成，私钥位于命名卷。

```powershell
.\.venv\Scripts\python.exe ops/init_prod_env.py
docker compose -f compose.yml -f compose.prod.yml config --quiet
docker compose -f compose.yml -f compose.prod.yml up -d --build --wait --wait-timeout 140
docker compose -f compose.yml -f compose.prod.yml exec -T nginx nginx -t
curl.exe -kfsS https://127.0.0.1:8443/api/v1/health/
.\.venv\Scripts\python.exe ops/smoke_prod.py
docker compose -f compose.yml -f compose.prod.yml --profile model up -d --build --wait --wait-timeout 140
```

本机探测使用自签证书，烟测需要安装 requirements.txt 中的 websockets。生产编排与模型配置均退出 0。Compose 配置仅 nginx 声明宿主机端口。证书服务正常完成并退出；数据库、缓存、Web、Nginx、模型健康。Worker 和 Beat 在运行。

```text
nginx: configuration file /etc/nginx/nginx.conf test is successful
HTTP 301 Location: https://127.0.0.1:8443/api/v1/health/
HTTPS 200 health: {"status": "ok", "database": "mysql", "cache": "redis", "realtime": "websocket"}
Security headers: Content-Security-Policy, Strict-Transport-Security, X-Content-Type-Options, Referrer-Policy, X-Frame-Options
SPA 200; built JavaScript 200 with gzip; catalog image 200
Media 200 image/jpeg
WebSocket 101; ready; pong; order_changed from separate Django process
Started parent process [1]
Started server process [10]
Started server process [11]
```

初次静态 JavaScript 探测返回 `text/javascript` 且未被 gzip，扩充 Nginx 的 MIME 类型后复测通过。WSS 使用真实订单参与者会话；通知由单独的 Django 进程提交留言产生，验证通过 Redis 送达。烟测使用合成商品及临时账号，执行结束清理。

## 演示回归

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test market
docker compose --profile model up -d --build --wait --wait-timeout 120
curl.exe -fsS http://127.0.0.1:8096/api/v1/health/
docker compose exec -T web python manage.py test market --verbosity 2
```

```text
System check identified no issues (0 silenced).
SQLite: Ran 50 tests in 5.105s / OK
Docker MySQL: Ran 50 tests in 6.349s / OK
Compose build/start/wait exit: 0
{"status":"ok","database":"mysql","cache":"redis","realtime":"websocket"}
```
