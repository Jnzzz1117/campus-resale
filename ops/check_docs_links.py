"""Check repository-relative links in the public Markdown documentation."""

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
FENCE = re.compile(r"^\s{0,3}(\x60{3,}|~{3,})(.*)$")
INLINE_CODE = re.compile(r"(\x60+).*?\1")
MARKDOWN_LINK = re.compile(r"\[[^\]\n]*\]\(\s*(?:<([^>\n]*)>|((?:\\.|[^()\s]|\([^()\n]*\))*))")
IMAGE_TAG = re.compile(r"""<img\b[^>]*?\bsrc\s*=\s*(['"])(.*?)\1""", re.IGNORECASE)


def targets(markdown):
    fence = ""
    for number, line in enumerate(markdown.splitlines(), 1):
        if match := FENCE.match(line):
            marker, tail = match.groups()
            if not fence:
                fence = marker
                continue
            if marker.startswith(fence) and not tail.strip():
                fence = ""
                continue
        if fence:
            continue
        line = INLINE_CODE.sub("", line)
        for match in MARKDOWN_LINK.finditer(line):
            yield number, match[1] if match[1] is not None else match[2]
        for match in IMAGE_TAG.finditer(line):
            yield number, match[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print a JSON report")
    args = parser.parse_args()
    files = [ROOT / "README.md", ROOT / "简历与面试.md", *sorted((ROOT / "docs").rglob("*.md"))]
    checked = 0
    broken = []
    for file in files:
        for line, target in targets(file.read_text(encoding="utf-8")):
            path = urlsplit(target.replace(r"\ ", " "))
            if path.scheme.lower() in {"https", "http", "mailto"} or not path.path:
                continue
            checked += 1
            if not (file.parent / unquote(path.path)).exists():
                broken.append({"file": file.relative_to(ROOT).as_posix(), "line": line, "target": target})
    if args.json:
        print(json.dumps({"links": checked, "files": len(files), "broken": broken}))
    else:
        for link in broken:
            message = "{file}:{line} -> {target}".format(**link)
            print(
                message.encode(sys.stdout.encoding or "utf-8", "backslashreplace").decode(
                    sys.stdout.encoding or "utf-8"
                )
            )
        print(f"checked {checked} links in {len(files)} files, {len(broken)} broken")
    return bool(broken)


if __name__ == "__main__":
    raise SystemExit(main())
