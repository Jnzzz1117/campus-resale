# Phase 5.3 · 简历、面试与数字速查

交付四版简历项目条目、三段口述稿、十五问和五张 STAR 卡。旧《简历与面试》由 113 行增至 121 行，新增导航与当前全栈版边界，旧演示表保留并加历史标记。对展示内容逐条核对技术名词、函数、评测口径和原始数字。

## 本机验证

```powershell
Select-String -LiteralPath 'market/services.py','market/outbox.py','market/sell_revision.py' -Pattern '^def reserve_listing\(','^def relay_event\(','^def revise_draft\('
Select-String -LiteralPath docs/phase-4-5-regression-fix.md,docs/sell-agent-multiturn-eval.md,docs/pricing-recall-eval.md,docs/phase-3-3-loadtest.md -Pattern '149 tests|92.83%|2,721.97|11/19|0.4667|315 次业务冲突'
.\.venv\Scripts\python.exe ops\check_portfolio_facts.py
.\.venv\Scripts\python.exe ops\check_portfolio_facts.py --json
.\.venv\Scripts\python.exe ops\check_docs_links.py
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```

```text
market/services.py:26:def reserve_listing(*, listing_id, buyer, version):
market/outbox.py:89:def relay_event(event_id):
market/sell_revision.py:85:def revise_draft(owner, draft_id, instruction):
facts: 40 rows, 40 verified, 0 failed
{"rows": 40, "verified": 40, "failed": 0, "failures": []}
checked 234 links in 50 files, 0 broken
All checks passed!
144 files already formatted
```

另在 D 盘临时副本把 2,721.97 ms 改成 2,721.98 ms，得到 `facts: 40 rows, 39 verified, 1 failed` 和退出码 1。原文件保留。格式核对脚本在项目 `.tmp/phase5/`，本机输出节选如下。

```text
CV A: 3 bullets, longest 35 Chinese characters
CV B: 6 bullets, longest 35 Chinese characters
CV C: 5 bullets, longest 35 Chinese characters
CV D: 5 bullets, longest 32 Chinese characters
60 秒自我介绍: 186 characters (limit 220)
1 分钟讲项目: 184 characters (limit 270)
3 分钟深挖: 570 characters (limit 780)
interview questions: 15
STAR Situation: longest 31 characters (limit 40)
STAR Task: longest 30 characters (limit 30)
STAR Action: longest 71 characters (limit 120)
STAR 30 秒口述: longest 74 characters (limit 120)
STAR cards: 5
```

## 采用的数字口径

- 工具链的 2,721.97 ms、29/29、0/29 和 87/99 均取同一份 v0.4.1 固定样例回归。v0.4.0 的失败数据另列。多轮修订均值与 P95 采用同一份当前报告 1,112.03 / 2,158.74 ms，附件里的 1,236.51 / 2,348.44 ms 不混用。
- TLS 5,332.22 ms 取根 README 里最终版的单独探针，该次工具流程走了降级。当前演示图探针和更早的 TLS 探针各有独立档案。
- 召回表保留假报价与 MAE 的差异，k6 只描述固定读请求与已实测档位。机器检查验证字面来源，数字语义和边界由人工对照报告核对。

## 本项改动统计

```text
 docs/portfolio/facts.md            | 69 +++++++++++++++++++++++------
 docs/portfolio/interview-script.md | 91 ++++++++++++++++++++++++++++++++++++++
 docs/portfolio/resume-bullets.md   | 67 ++++++++++++++++++++++++++++
 docs/portfolio/star-stories.md     | 68 ++++++++++++++++++++++++++++
 ops/check_portfolio_facts.py       | 77 ++++++++++++++++++++++++++++++++
 简历与面试.md                      | 10 ++++-
 6 files changed, 367 insertions(+), 15 deletions(-)
```
