"""Start the optional local vision runtime using the files in local-model/."""

import os
import subprocess
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

LOCAL = Path(__file__).resolve().parent / "local-model"
ENGINE = LOCAL / "engine" / "llama-server.exe"
WEIGHTS = LOCAL / "Qwen3.5-0.8B-Q4_0.gguf"
PROJECTOR = LOCAL / "mmproj-Qwen3.5-0.8B-Q8_0.gguf"


def start_local_model():
    if not all(path.is_file() for path in (ENGINE, WEIGHTS, PROJECTOR)):
        return "本地模型组件未齐全，可以使用文字规则。"
    try:
        with build_opener(ProxyHandler({})).open("http://127.0.0.1:8097/health", timeout=0.5):
            return "帮卖模型已就绪。"
    except (URLError, OSError):
        pass
    # A loading model responds with HTTP 503. In that case reuse the process.
    try:
        import socket

        with socket.create_connection(("127.0.0.1", 8097), timeout=0.5):
            return "模型端口已在使用，请稍候。"
    except OSError:
        pass
    args = [
        str(ENGINE),
        "-m",
        str(WEIGHTS),
        "--mmproj",
        str(PROJECTOR),
        "--host",
        "127.0.0.1",
        "--port",
        "8097",
        "-c",
        "4096",
        "--parallel",
        "1",
        "--alias",
        "Qwen3.5-0.8B",
        "--no-webui",
        "--reasoning-budget",
        "0",
        "-ngl",
        "0",
    ]
    try:
        with (LOCAL / "inference.log").open("ab") as log:
            subprocess.Popen(
                args,
                cwd=LOCAL,
                stdout=log,
                stderr=log,
                stdin=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
    except OSError:
        return "本地模型启动失败，可以使用文字规则。"
    return "正在后台启动帮卖模型。"
