"""Create persistent local production credentials without printing or replacing them."""

import os
import secrets
from pathlib import Path


def main():
    target = Path(__file__).resolve().parents[1] / "ops-data" / "prod.env"
    target.parent.mkdir(parents=True, exist_ok=True)
    values = {
        "MARKET_SECRET_KEY": secrets.token_hex(32),
        "MYSQL_DATABASE": "shiji",
        "MYSQL_USER": "shiji",
        "MYSQL_PASSWORD": secrets.token_hex(24),
        "MYSQL_ROOT_PASSWORD": secrets.token_hex(24),
    }
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        print("Using existing isolated production credentials.")
    else:
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            output.writelines(f"{name}={value}\n" for name, value in values.items())
        print("Created isolated production credentials under ops-data.")


if __name__ == "__main__":
    main()
