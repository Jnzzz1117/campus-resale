"""Start the local Compose stack from Windows Explorer or PyCharm."""

import argparse
import os
import runpy
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"


def docker_client():
    installed_on_d = Path(r"D:\Docker\resources\bin\docker.exe")
    if installed_on_d.is_file():
        return installed_on_d
    docker = shutil.which("docker.exe") or shutil.which("docker")
    return Path(docker) if docker else None


def site_url():
    file_port = "8096"
    for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
        key, separator, value = line.partition("=")
        if separator and key.strip() == "MARKET_PORT":
            file_port = value.strip().strip("\"'")
    port = os.environ.get("MARKET_PORT") or file_port or "8096"
    return f"http://127.0.0.1:{port}/app/"


def start_full(*, open_browser):
    docker = docker_client()
    if docker is None:
        print("没有找到 Docker。请先安装或打开 Docker Desktop。", file=sys.stderr)
        return 1

    env = os.environ.copy()
    env["PATH"] = str(docker.parent) + os.pathsep + env.get("PATH", "")
    try:
        engine = subprocess.run(
            [str(docker), "info", "--format", "{{.ServerVersion}}"],
            cwd=ROOT,
            env=env,
            capture_output=True,
            timeout=12,
        )
    except (OSError, subprocess.TimeoutExpired):
        print("Docker 没有响应。请打开 Docker Desktop，等引擎就绪后再启动。", file=sys.stderr)
        return 1
    if engine.returncode != 0:
        print("Docker 引擎还未就绪。请打开 Docker Desktop，等它启动完成。", file=sys.stderr)
        return 1

    if not ENV_FILE.is_file():
        runpy.run_path(str(ROOT / "ops" / "init_env.py"))
    command = [str(docker), "compose"]
    models = ROOT / "local-model"
    optional = []
    if all((models / name).is_file() for name in ("Qwen3.5-0.8B-Q4_0.gguf", "mmproj-Qwen3.5-0.8B-Q8_0.gguf")):
        optional.append("model")
    if (models / "bge-small-zh-v1.5-f16.gguf").is_file():
        optional.append("embed")
    if len(optional) == 2:
        command.extend(["--profile", "model"])
    command.extend(["up", "-d", "--build", "--wait", "--wait-timeout", "120"])
    if len(optional) == 1:
        command.extend(["web", "worker", "beat", *optional])
    print("正在构建并启动拾集。", flush=True)
    try:
        completed = subprocess.run(command, cwd=ROOT, env=env, check=False)
    except OSError as exc:
        print(f"无法调用 Docker Compose。{exc}", file=sys.stderr)
        return 1
    if completed.returncode:
        print("拾集未能启动，请查看上方第一条 Docker Compose 报错。", file=sys.stderr)
        return completed.returncode

    url = site_url()
    print(f"拾集已启动。{url}", flush=True)
    if open_browser and not webbrowser.open(url):
        print("浏览器未自动打开，可以复制上面的地址。")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true")
    options = parser.parse_args()
    sys.exit(start_full(open_browser=not options.no_browser))
