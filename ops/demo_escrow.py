"""Run two real workflows against the local mock-payment demo on port 8096."""

import argparse
import json
import subprocess
from decimal import Decimal
from http.cookiejar import CookieJar
from pathlib import Path
from time import sleep
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener
from uuid import uuid4

HOST = "http://127.0.0.1:8096"
ROOT = Path(__file__).resolve().parents[1]


class DemoClient:
    def __init__(self, role):
        self.cookies = CookieJar()
        self.opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(self.cookies))
        self.request("/app/")
        self.request(f"/demo/{role}/", {"next": "/app/"}, form=True)
        session = self.request("/api/v1/session/")
        if not session["demo"] or not session["user"]:
            raise RuntimeError("Local demo role is unavailable")

    def request(self, path, fields=None, *, form=False):
        headers = {"Referer": f"{HOST}/app/"}
        data = None
        if fields is not None:
            token = next(cookie.value for cookie in self.cookies if cookie.name == "csrftoken")
            headers["X-CSRFToken"] = token
            headers["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
            data = (urlencode(fields) if form else json.dumps(fields, ensure_ascii=False)).encode("utf-8")
        with self.opener.open(Request(HOST + path, data=data, headers=headers), timeout=15) as response:
            return json.load(response) if response.headers.get_content_type() == "application/json" else None

    def api(self, path, fields=None):
        return self.request(f"/api/v1/{path}", fields)


def order_path(seller, buyer, label):
    listing = seller.api(
        "listings/",
        {
            "title": f"Phase 2 演练 {label} {uuid4().hex[:7]}",
            "category": "sports",
            "condition": "good",
            "description": "本机模拟担保交易验收",
            "price": "128.00",
        },
    )
    order = buyer.api(f"listings/{listing['id']}/reserve/", {"version": listing["version"]})
    path = f"orders/{order['id']}/"
    pending = buyer.api(path + "payments/", {})
    if pending["payment"]["state"] != "pending":
        raise RuntimeError("Payment did not reach pending")
    paid = buyer.api(path + "pay/", {})
    if paid["payment"]["state"] != "held":
        raise RuntimeError("Payment did not enter escrow")
    return path


def manage(*args):
    return subprocess.run(
        ["docker", "compose", "exec", "-T", "web", "python", "manage.py", *args],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        timeout=30,
    )


def reconcile():
    for _ in range(4):
        flushed = manage("process_outbox")
        if flushed.returncode:
            raise RuntimeError("process_outbox failed")
        result = manage("reconcile_ledger", "--json", "--strict")
        data = json.loads(result.stdout)
        if result.returncode == 0:
            return data
        sleep(1)
    raise RuntimeError("Ledger did not reconcile after the outbox was processed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run", action="store_true", required=True, help="Create two local mock transactions."
    )
    parser.parse_args()
    seller, buyer = DemoClient("seller"), DemoClient("buyer")
    opening = Decimal(seller.api("wallet/")["balance"])
    release_path = order_path(seller, buyer, "放款")
    seller.api(release_path + "transition/", {"action": "complete"})
    released = seller.api(release_path)
    if (released["state"], released["payment"]["state"]) != ("completed", "released"):
        raise RuntimeError("Release did not finish")
    released_proof = reconcile()
    wallet = seller.api("wallet/")
    if Decimal(wallet["balance"]) - opening != Decimal("121.60"):
        raise RuntimeError("Unexpected seller payout")
    print(
        json.dumps(
            {
                "flow": "release",
                "order": released["id"],
                "payment": released["payment"]["state"],
                "wallet": wallet["balance"],
                "wallet_delta": "121.60",
                "reconciliation": released_proof["summary"],
            },
            ensure_ascii=False,
        ),
        flush=True,
    )

    refund_path = order_path(seller, buyer, "退款")
    buyer.api(refund_path + "transition/", {"action": "cancel"})
    refunded = buyer.api(refund_path)
    if (refunded["state"], refunded["payment"]["state"]) != ("cancelled", "refunded"):
        raise RuntimeError("Refund did not finish")
    refunded_proof = reconcile()
    if seller.api("wallet/")["balance"] != wallet["balance"]:
        raise RuntimeError("Refund changed the seller wallet")
    print(
        json.dumps(
            {
                "flow": "refund",
                "order": refunded["id"],
                "payment": refunded["payment"]["state"],
                "wallet": wallet["balance"],
                "reconciliation": refunded_proof["summary"],
            },
            ensure_ascii=False,
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
