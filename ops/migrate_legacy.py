"""Copy an existing SQLite database into an empty Compose MySQL database."""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXPORT = ("auth.user", "auth.group", "market")
MODELS = (
    "auth.user",
    "auth.group",
    "market.listing",
    "market.order",
    "market.ordernote",
    "market.orderevent",
    "market.sellingdraft",
)


def manage(env, *args):
    subprocess.run([sys.executable, "-B", "manage.py", *args], cwd=ROOT, env=env, check=True)


def dotenv():
    output = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        if line and not line.startswith("#"):
            key, _, value = line.partition("=")
            if key and value:
                output[key] = value
    return output


def dump(env, target):
    manage(env, "dumpdata", *EXPORT, "--natural-foreign", "--output", str(target), "--verbosity", "0")
    raw = json.loads(target.read_text(encoding="utf-8-sig"))
    return {(row["model"], row["pk"]): row["fields"] for row in raw}


def migrate(source):
    directory = ROOT / "ops-data" / ("legacy-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    directory.mkdir(parents=True)
    backup = directory / "original.sqlite3"
    clone = directory / "migrated.sqlite3"
    src = sqlite3.connect(source.resolve(strict=True).as_uri() + "?mode=ro", uri=True)
    try:
        for file in [backup, clone]:
            with sqlite3.connect(file) as dest:
                src.backup(dest)
    finally:
        src.close()

    old = {**os.environ, "MARKET_DB_ENGINE": "sqlite", "MARKET_DB_PATH": str(clone), "MARKET_REDIS_URL": ""}
    new = {
        **os.environ,
        **dotenv(),
        "MARKET_DB_ENGINE": "mysql",
        "MYSQL_HOST": "127.0.0.1",
        "MYSQL_PORT": "3309",
        "MARKET_REDIS_URL": "",
    }
    manage(old, "migrate", "--noinput", "--verbosity", "0")
    manage(new, "migrate", "--noinput", "--verbosity", "0")
    existing = dump(new, directory / "mysql-before.json")
    if existing:
        raise SystemExit("MySQL target contains app data. Refusing to overwrite it.")
    fixture = directory / "sqlite-export.json"
    expected = dump(old, fixture)
    manage(new, "loaddata", str(fixture), "--verbosity", "0")
    loaded = dump(new, directory / "mysql-after.json")
    if expected != loaded:
        missing = len(expected.keys() - loaded.keys())
        extra = len(loaded.keys() - expected.keys())
        changed = sum(expected[key] != loaded[key] for key in expected.keys() & loaded.keys())
        raise SystemExit(f"Data verification failed: {missing} missing, {extra} extra, {changed} changed.")
    counts = Counter(model for model, pk in expected)
    result = {
        "source": "SQLite",
        "target": "MySQL",
        "verified_equal": True,
        "counts": {name: counts[name] for name in MODELS},
    }
    (directory / "verified.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "db.sqlite3")
    migrate(parser.parse_args().source)
