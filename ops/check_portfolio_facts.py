"""Verify literal evidence for each numeric row in the portfolio fact table."""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "docs/portfolio/facts.md"
START = "<!-- FACTS:START -->"
END = "<!-- FACTS:END -->"
HEADER = "| 数值（原文写法） | 含义 / 口径 | 证据文件（仓库相对路径） |"


def parse_rows(source):
    lines = source.splitlines()
    if lines.count(START) != 1 or lines.count(END) != 1:
        raise ValueError("Expected exactly one pair of fact markers")
    start, end = lines.index(START), lines.index(END)
    if end <= start + 2 or lines[start + 1].strip() != HEADER:
        raise ValueError("Fact markers must enclose the expected Markdown table")
    divider = [col.strip() for col in lines[start + 2].strip().strip("|").split("|")]
    if len(divider) != 3 or any(col != "---" for col in divider):
        raise ValueError("Expected a three-column Markdown table divider")
    return [
        (index, line.strip()) for index, line in enumerate(lines[start + 3 : end], start + 4) if line.strip()
    ]


def verify_row(row):
    columns = [part.strip() for part in row.strip("|").split("|")]
    if not row.startswith("|") or not row.endswith("|") or len(columns) < 3 or not all(columns[:3]):
        raise ValueError("Expected a complete fact row")
    value, _, name = columns[:3]
    path = ROOT / name
    if Path(name).is_absolute() or not path.resolve().is_relative_to(ROOT):
        raise ValueError("Evidence must be a repository-relative file")
    if value not in path.read_text(encoding="utf-8"):
        raise ValueError(f"{value!r} is not present in {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, default=DEFAULT)
    parser.add_argument("--json", action="store_true", help="Print a JSON report")
    args = parser.parse_args()
    failures = []
    rows = []
    verified = 0
    try:
        rows = parse_rows((ROOT / args.file).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        failures.append({"line": None, "reason": str(exc)})

    for line, row in rows:
        try:
            verify_row(row)
        except (OSError, ValueError) as exc:
            failures.append({"line": line, "reason": str(exc)})
        else:
            verified += 1

    if not failures and len(rows) < 20:
        failures.append({"line": None, "reason": "Expected at least 20 evidence rows"})

    report = {"rows": len(rows), "verified": verified, "failed": len(failures)}
    if args.json:
        print(json.dumps({**report, "failures": failures}))
    else:
        for item in failures:
            message = "line {line}: {reason}".format(**item)
            print(message.encode("ascii", errors="backslashreplace").decode("ascii"))
        print("facts: {rows} rows, {verified} verified, {failed} failed".format(**report))
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())
