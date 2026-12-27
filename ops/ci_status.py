"""Wait for the required GitHub Actions jobs for an already-pushed revision."""

import argparse
import json
import os
import subprocess
import sys
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

REPO = "Jnzzz1117/campus-resale"
WORKFLOW = ".github/workflows/ci.yml"
JOBS = {"lint", "test-sqlite", "test-mysql", "frontend", "docker"}
FALLBACK_PROXY = "http://127.0.0.1:7897"


def credentials():
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
    result = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        env=env,
        timeout=20,
    )
    data = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    if result.returncode or not data.get("password"):
        raise RuntimeError("Git Credential Manager has no GitHub credential")
    return data["password"]


def api(token, path):
    request = Request(
        f"https://api.github.com/repos/{REPO}{path}",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "shiji-ci",
        },
    )
    for proxy in ({}, {"https": FALLBACK_PROXY}):
        try:
            with build_opener(ProxyHandler(proxy)).open(request, timeout=15) as response:
                return json.load(response)
        except HTTPError as exc:
            raise RuntimeError(f"GitHub API responded HTTP {exc.code}") from None
        except (URLError, TimeoutError, OSError):
            if proxy:
                raise RuntimeError("GitHub API unavailable from direct connection and local proxy") from None


def wait_for_run(token, sha, wait):
    until = monotonic() + 60
    query = urlencode({"head_sha": sha, "per_page": 10})
    while True:
        runs = api(token, f"/actions/runs?{query}")["workflow_runs"]
        run = next((row for row in runs if row["path"].split("@", 1)[0] == WORKFLOW), None)
        if run is not None:
            break
        if not wait or monotonic() >= until:
            raise RuntimeError("No matching workflow run")
        sleep(5)

    until = monotonic() + 20 * 60
    while wait and run["status"] != "completed" and monotonic() < until:
        sleep(30)
        run = api(token, f"/actions/runs/{run['id']}")
    print(f"Run: {run['html_url']} ({run['status']}, {run['conclusion']})", flush=True)
    if run["status"] != "completed":
        raise RuntimeError("Workflow run has not completed")
    jobs = api(token, f"/actions/runs/{run['id']}/jobs?filter=latest&per_page=100")["jobs"]
    for job in jobs:
        print(f"{job['name']}: {job['conclusion']}")
        if job["conclusion"] != "success":
            print(f"  {job['html_url']}")
            for step in job.get("steps", []):
                if step["conclusion"] != "success":
                    print(f"  {step['name']}: {step['conclusion']}")
    passed = {job["name"] for job in jobs if job["conclusion"] == "success"}
    return run["conclusion"] == "success" and JOBS <= passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha", default="HEAD")
    parser.add_argument("--wait", action="store_true")
    args = parser.parse_args()
    try:
        sha = subprocess.check_output(
            ["git", "rev-parse", "--verify", "--end-of-options", f"{args.sha}^{{commit}}"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return 0 if wait_for_run(credentials(), sha, args.wait) else 1
    except (RuntimeError, subprocess.SubprocessError) as exc:
        if isinstance(exc, RuntimeError):
            print(str(exc), file=sys.stderr)
        else:
            print("Cannot resolve Git revision or credential", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
