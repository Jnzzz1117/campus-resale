# Phase 5.4 · 作品集入口与 README

[作品集入口](portfolio/README.md) 汇总场景、架构、实测、启动命令和简历面试材料。根 README 的 38 字定位保留，旧的顶层 Mermaid 换为离线 SVG，新增「30 秒读懂拾集」、文档索引入口和录屏说明。旧正文、历史数字与其它图表保留。根 README 从 407 行变为 417 行。

## 徽章 HEAD 检查

用 `curl.exe -ILsS --connect-timeout 5 --max-time 13 -o NUL -w '%{http_code}'` 请求。GitHub Actions 徽章直连超时，改走本机代理后返回 200。其余徽章直连 200。

```text
200 local proxy https://github.com/Jnzzz1117/campus-resale/actions/workflows/ci.yml/badge.svg
200 direct https://img.shields.io/github/v/release/Jnzzz1117/campus-resale
200 direct https://img.shields.io/badge/tests-149-238636
200 direct https://img.shields.io/badge/coverage-92.83%25-238636
200 direct https://img.shields.io/badge/Python-3.13-3776ab
```

徽章代表本轮检查时的 HTTP 状态，链接脚本跳过外链。录屏仍待作者本机录制，入口与脚本同步预留相同标记。

## CI 和本机检查

工作流只在 `lint` 的 Ruff 格式检查之后追加两步。

```yaml
- run: python ops/check_docs_links.py
- run: python ops/check_portfolio_facts.py
```

```powershell
.\.venv\Scripts\python.exe ops\check_docs_links.py
.\.venv\Scripts\python.exe ops\check_portfolio_facts.py
.\.venv\Scripts\python.exe ops\build_architecture_svg.py --check
```

```text
checked 285 links in 52 files, 0 broken
facts: 40 rows, 40 verified, 0 failed
architecture SVG matches (15636 bytes)
```

## 本项改动统计

```text
 .github/workflows/ci.yml |  2 ++
 README.md                | 32 ++++++++++++++-------
 docs/portfolio/README.md | 74 ++++++++++++++++++++++++++++++++++++++++++++++++
 3 files changed, 97 insertions(+), 11 deletions(-)
```
