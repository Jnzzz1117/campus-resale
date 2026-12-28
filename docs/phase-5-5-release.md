# Phase 5.5 · 作品集发布验收

Phase 5 汇总架构、演示、简历、面试和可复核数字。前四项各自推送到 main 并等待五项 CI。只有文档、标准库工具和 lint 的两条文档检查发生变更。录屏由作者本机录制。

| 已验收子项 | 本机证据 | 该提交 CI |
| --- | --- | --- |
| 5.1 架构总图 | [SVG 与链路](phase-5-1-architecture.md) | [a387422](https://github.com/Jnzzz1117/campus-resale/actions/runs/52233941720) |
| 5.2 演示脚本 | [彩排与接口实测](phase-5-2-demo-script.md) | [9503590](https://github.com/Jnzzz1117/campus-resale/actions/runs/52234774657) |
| 5.3 简历与面试 | [数字与内容校验](phase-5-3-resume-interview.md) | [ecd3e56](https://github.com/Jnzzz1117/campus-resale/actions/runs/52287836859) |
| 5.4 作品集入口 | [首页与 CI](phase-5-4-portfolio-readme.md) | [14cd25b](https://github.com/Jnzzz1117/campus-resale/actions/runs/52288516544) |

## 本机最终命令

```powershell
$env:Path = 'D:\Docker\resources\bin;' + $env:Path
Set-Location 'D:\Codex\campus-resale'
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe manage.py test market
.\.venv\Scripts\python.exe -m coverage run manage.py test market
.\.venv\Scripts\python.exe -m coverage report --precision=2
docker compose exec -T web python manage.py test market
docker compose exec -T web python manage.py reconcile_ledger --strict
Push-Location frontend
node.exe --test tests/sse.test.mjs
Pop-Location
.\.venv\Scripts\python.exe ops\build_architecture_svg.py --check
.\.venv\Scripts\python.exe ops\check_docs_links.py
.\.venv\Scripts\python.exe ops\check_portfolio_facts.py
.\.venv\Scripts\python.exe -c "import xml.etree.ElementTree as ET; r=ET.parse(r'docs\portfolio\architecture.svg').getroot(); print(r.tag, r.attrib.get('viewBox'), len(list(r.iter())))"
docker compose --profile model --profile observability config --services
docker compose -f compose.yml -f compose.prod.yml --profile model --profile observability config --services
git status --short
git log --oneline -8
git tag --sort=-creatordate
git push origin main
.\.venv\Scripts\python.exe ops\ci_status.py --wait
```

```text
System check identified no issues (0 silenced).
All checks passed!
147 files already formatted
SQLite: Ran 149 tests in 12.484s / OK
SQLite with coverage: Ran 149 tests in 15.774s / OK
TOTAL 4729 339 92.83%
Docker MySQL: Ran 149 tests in 20.763s / OK
DB vendor: mysql
journal_balanced: PASS
account_balance: PASS
escrow_liability: PASS
gateway_clearing: PASS
revenue_fees: PASS
wallet_balances: PASS
order_payment_consistency: PASS
daily_metrics: PASS
# tests 5
# pass 5
# fail 0
architecture SVG matches (15636 bytes)
checked 289 links in 53 files, 0 broken
facts: 40 rows, 40 verified, 0 failed
{http://www.w3.org/2000/svg}svg 0 0 1600 1000 161
rect: 32 text: 68 arrows: 17 bytes: 15636
```

两套 Compose 配置的实际服务名单如下，顺序采用本轮命令输出。

```text
演示
db
redis
web
beat
embed
model
prometheus
grafana
worker

生产覆盖层
certificate
prometheus
grafana
model
redis
db
web
beat
embed
nginx
worker
```

最终证据提交前 `git status --short` 为空。对基线的业务路径 `git diff --exit-code v0.4.1 -- market campus_market frontend templates static compose.yml compose.prod.yml` 返回 0。Git 日志以 `14cd25b docs: publish portfolio entry and gate documentation in CI` 开头，旧标签核对为 v0.4.1、v0.4.0、v0.3.0、v0.1.0、v0.2.0。

## 远端发布证据

标签指向包含本页的最终提交。最终提交的 CI 通过后再推 annotated tag，标签的五项 CI 通过后创建 Release。因此本页保留打标签前的本机记录，远端结果附在 [v0.5.0 Release](https://github.com/Jnzzz1117/campus-resale/releases/tag/v0.5.0) 和 [Issue #3](https://github.com/Jnzzz1117/campus-resale/issues/3)。本机远端验收原始输出保存为项目 `.tmp/phase5/5.5-remote.txt`，包含 main 与标签的 CI、标签和旧 Release 核对、Issue 状态、仓库 About 及清洁工作区。

## 已知限制

录屏仍需作者本机制作和上传。仓库没有公开在线 Demo，许可证尚待作者决定。链接核验只检查仓库相对路径，SVG 布局变动需同步生成脚本。

## 本项改动统计

```text
 docs/phase-5-5-release.md | 111 ++++++++++++++++++++++++++++++++++++++++++++++
 1 file changed, 111 insertions(+)
```
