"""Initialize production credentials and add a missing mock-payment secret safely."""

import os
import secrets
from pathlib import Path


def main():
    target = Path(__file__).resolve().parents[1] / "ops-data" / "prod.env"
    target.parent.mkdir(parents=True, exist_ok=True)
    lock = target.with_name("prod.env.init.lock")
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    temp = target.with_name("prod.env.init.tmp")
    try:
        if target.exists():
            contents = target.read_text(encoding="utf-8")
            if any(
                line.partition("=")[0] == "MOCKPAY_WEBHOOK_SECRET" and line.partition("=")[2].strip()
                for line in contents.splitlines()
            ):
                print("Using existing isolated production credentials.")
                return
            old = [
                line for line in contents.splitlines() if line.partition("=")[0] != "MOCKPAY_WEBHOOK_SECRET"
            ]
            contents = "\n".join(old).rstrip("\n") + "\n"
            values = {}
        else:
            contents = ""
            values = {
                "MARKET_SECRET_KEY": secrets.token_hex(32),
                "MYSQL_DATABASE": "shiji",
                "MYSQL_USER": "shiji",
                "MYSQL_PASSWORD": secrets.token_hex(24),
                "MYSQL_ROOT_PASSWORD": secrets.token_hex(24),
            }
        values["MOCKPAY_WEBHOOK_SECRET"] = secrets.token_hex(32)
        output_fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(output_fd, "w", encoding="utf-8") as output:
            output.write(contents)
            output.writelines(f"{name}={value}\n" for name, value in values.items())
        temp.replace(target)
        print("Production credential set initialized in ops-data.")
    finally:
        temp.unlink(missing_ok=True)
        lock.unlink()


if __name__ == "__main__":
    main()
