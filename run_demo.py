"""Local-only demo launcher. Running twice opens the same site."""

import os
import sys
import threading
import time
import webbrowser
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

import django
from django.core.management import call_command, execute_from_command_line

from run_model import start_local_model

BASE = Path(__file__).resolve().parent
ADDRESS = "127.0.0.1:8096"
URL = f"http://{ADDRESS}/"


def ready():
    try:
        # Loopback checks should not use a configured HTTP proxy.
        with build_opener(ProxyHandler({})).open(URL, timeout=1.0) as response:
            return "拾集" in response.read(4096).decode("utf-8", errors="ignore")
    except (URLError, OSError):
        return False


def show():
    if "--no-browser" not in sys.argv:
        webbrowser.open(URL)


def wait_for_start():
    for _ in range(35):
        if ready():
            show()
            return
        time.sleep(0.25)


def main():
    os.chdir(BASE)
    print(start_local_model(), flush=True)
    if ready():
        print(f"拾集已就绪，访问 {URL}")
        show()
        return
    os.environ["DJANGO_SETTINGS_MODULE"] = "campus_market.settings"
    os.environ["MARKET_DEMO"] = "1"
    os.environ["MARKET_DEBUG"] = "1"
    django.setup()
    call_command("migrate", interactive=False, verbosity=0)
    call_command("seed_demo")
    print(f"本机演示地址 {URL}，按 Ctrl+C 停止。", flush=True)
    threading.Thread(target=wait_for_start, daemon=True).start()
    execute_from_command_line(["manage.py", "runserver", ADDRESS, "--noreload"])


if __name__ == "__main__":
    main()
