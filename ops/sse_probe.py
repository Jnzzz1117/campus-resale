"""Run an authenticated SSE smoke probe over urllib or curl -N."""

import argparse
import json
import os
import shutil
import ssl
import subprocess
from http.cookiejar import CookieJar
from time import perf_counter
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPCookieProcessor, HTTPSHandler, ProxyHandler, Request, build_opener

STREAM = "/api/v1/seller/drafts/stream/"
DESCRIPTION = "出售头戴式蓝牙耳机，成色良好，只在图书馆自习用过。"


def csrf(cookies):
    return next(cookie.value for cookie in cookies if cookie.name == "csrftoken")


def authenticate(opener, cookies, base, username):
    login = base + "/accounts/login/"
    with opener.open(login, timeout=15):
        pass
    if username:
        endpoint = login
        form = {"username": username, "password": os.environ["SHIJI_SSE_PROBE_PASSWORD"]}
    else:
        endpoint = base + "/demo/seller/"
        form = {}
    form["csrfmiddlewaretoken"] = csrf(cookies)
    req = Request(endpoint, urlencode(form).encode(), {"Referer": login, "Origin": base})
    with opener.open(req, timeout=15):
        pass
    with opener.open(base + "/api/v1/session/", timeout=15) as result:
        if not json.load(result)["user"]:
            raise RuntimeError("Probe did not authenticate")


def read_frames(stream, started, min_gap):
    previous = started
    first = None
    current = {}
    for raw in stream:
        line = raw.decode("utf-8").rstrip("\r\n")
        if line.startswith(":"):
            print(line, flush=True)
        elif line:
            key, _, value = line.partition(": ")
            current[key] = value
        elif "event" in current:
            event = current["event"]
            data = json.loads(current["data"])
            now = perf_counter()
            if first is None:
                first = now
            print(
                f"t={1000 * (now - started):.2f}ms gap={1000 * (now - previous):.2f}ms "
                f"{event} {json.dumps(data, ensure_ascii=False)}",
                flush=True,
            )
            previous = now
            current.clear()
            if event == "done":
                if not data["ok"] or 1000 * (now - first) < min_gap:
                    raise RuntimeError("SSE successfully separated frames could not be verified")
                return
    raise RuntimeError("SSE connection ended without done")


def curl_stream(args, cookies, headers, body):
    curl = shutil.which("curl.exe") or shutil.which("curl")
    if curl is None:
        raise RuntimeError("curl is unavailable")
    config = [f"url = {json.dumps(args.base_url + STREAM)}"]
    for key, value in headers.items():
        config.append(f"header = {json.dumps(key + ': ' + value)}")
    cookie = "; ".join(f"{cookie.name}={cookie.value}" for cookie in cookies)
    config.extend((f"cookie = {json.dumps(cookie)}", f"data = {json.dumps(body.decode())}"))
    command = [curl, "-fsSN", "--include", "--max-time", "115", "--config", "-"]
    if args.ca_file:
        command.extend(("--cacert", args.ca_file))
    elif args.insecure:
        command.append("--insecure")
    started = perf_counter()
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        process.stdin.write(("\n".join(config) + "\n").encode())
        process.stdin.close()
        try:
            status = process.stdout.readline().decode().strip()
            print(status, flush=True)
            response_headers = {}
            while line := process.stdout.readline():
                if line in (b"\r\n", b"\n"):
                    break
                key, _, value = line.decode().partition(":")
                response_headers[key.lower()] = value.strip()
            if " 200 " not in status or not response_headers.get("content-type", "").startswith(
                "text/event-stream"
            ):
                raise RuntimeError("Unexpected curl response")
            read_frames(process.stdout, started, args.min_gap_ms)
        finally:
            if process.poll() is None:
                try:
                    process.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    process.terminate()
        if process.returncode:
            raise RuntimeError("curl did not finish successfully")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8096")
    trust = parser.add_mutually_exclusive_group()
    trust.add_argument("--ca-file")
    trust.add_argument("--insecure", action="store_true")
    parser.add_argument("--username")
    parser.add_argument("--example", action="store_true")
    parser.add_argument("--curl", action="store_true")
    parser.add_argument("--min-gap-ms", type=float, default=0)
    args = parser.parse_args()
    args.base_url = args.base_url.rstrip("/")
    url = urlsplit(args.base_url)
    if url.hostname not in {"127.0.0.1", "localhost"} or url.scheme not in {"http", "https"} or url.path:
        parser.error("Use a loopback origin.")
    context = (
        ssl._create_unverified_context() if args.insecure else ssl.create_default_context(cafile=args.ca_file)
    )
    cookies = CookieJar()
    opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(cookies), HTTPSHandler(context=context))
    authenticate(opener, cookies, args.base_url, args.username)
    payload = {"mode": "example"} if args.example else {"description": DESCRIPTION, "demo": not args.username}
    body = json.dumps(payload).encode()
    headers = {
        "Content-Type": "application/json",
        "X-CSRFToken": csrf(cookies),
        "Origin": args.base_url,
        "Accept": "text/event-stream",
    }
    if args.curl:
        curl_stream(args, cookies, headers, body)
        return
    started = perf_counter()
    with opener.open(Request(args.base_url + STREAM, body, headers), timeout=100) as result:
        print(f"HTTP {result.status} content-type={result.headers['Content-Type']}", flush=True)
        if not result.headers["Content-Type"].startswith("text/event-stream"):
            raise RuntimeError("Expected a streaming response")
        read_frames(result, started, args.min_gap_ms)


if __name__ == "__main__":
    main()
