"""Initialize local Compose credentials without overwriting existing settings."""

import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1]
values = (root / ".env.example").read_text(encoding="utf-8")
for marker in ("generate_a_password", "generate_a_different_password", "generate_a_django_secret"):
    values = values.replace(marker, secrets.token_hex(24))
try:
    with (root / ".env").open("x", encoding="utf-8") as out:
        out.write(values)
except FileExistsError:
    print("Using existing .env.")
else:
    print("Created .env with local credentials.")
