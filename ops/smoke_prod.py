"""Verify the isolated local TLS stack, including an authenticated cross-process order event."""

import http.client
import json
import re
import ssl
import subprocess

from websockets.sync.client import connect

COMPOSE = ("docker", "compose", "-f", "compose.yml", "-f", "compose.prod.yml")
HOST = "127.0.0.1"
ORIGIN = f"https://{HOST}:8443"
TLS = ssl._create_unverified_context()  # Smoke test for the local self-signed certificate only.

CREATE_FIXTURE = """
from io import BytesIO
import json
from uuid import uuid4
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import Client
from PIL import Image
from market.models import Listing
from market.services import reserve_listing

prefix = f"p1-wss-{uuid4().hex}"
users = get_user_model()
seller = users.objects.create_user(prefix + "-seller")
buyer = users.objects.create_user(prefix + "-buyer")
listing = Listing.objects.create(
    seller=seller, title="HTTPS 验证商品", category="books", condition="good", price=10,
)
photo = BytesIO()
Image.new("RGB", (8, 8), "white").save(photo, format="JPEG")
listing.photo.save(prefix + ".jpg", ContentFile(photo.getvalue()))
order, _ = reserve_listing(listing_id=listing.pk, buyer=buyer, version=1)
client = Client()
client.force_login(buyer)
session = client.cookies["sessionid"].value
print(json.dumps({"order": order.pk, "buyer": buyer.pk, "listing": listing.pk, "seller": seller.pk,
                  "media": listing.photo.url, "session": session}))
"""


def shell(code):
    result = subprocess.run(
        (*COMPOSE, "exec", "-T", "web", "python", "manage.py", "shell", "-c", code),
        capture_output=True,
        encoding="utf-8",
        timeout=30,
    )
    if result.returncode:
        # The subprocess can handle temporary session keys. Keep its raw output private.
        raise RuntimeError(f"Production fixture command failed (exit {result.returncode})")
    return result.stdout.strip().splitlines()[-1] if result.stdout.strip() else ""


def request(path, *, https=True, headers=None):
    client = (
        http.client.HTTPSConnection(HOST, 8443, timeout=10, context=TLS)
        if https
        else http.client.HTTPConnection(HOST, 8088, timeout=10)
    )
    try:
        client.request("GET", path, headers=headers or {})
        response = client.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        client.close()


def check_http():
    path = "/api/v1/health/"
    status, headers, _ = request(path, https=False)
    assert (status, headers["Location"]) == (301, ORIGIN + path)
    print(f"HTTP {status} Location: {headers['Location']}")

    status, headers, body = request(path)
    health = json.loads(body)
    assert status == 200 and health["status"] == "ok" and health["database"] == "mysql"
    assert health["cache"] == "redis"
    required = (
        "Content-Security-Policy",
        "Strict-Transport-Security",
        "X-Content-Type-Options",
        "Referrer-Policy",
        "X-Frame-Options",
    )
    for name in required:
        assert headers.get(name), f"Missing security header {name}"
    print("HTTPS 200 health:", json.dumps(health, ensure_ascii=False))
    print("Security headers:", ", ".join(required))

    status, _, index = request("/app/")
    assert status == 200
    asset = re.search(rb'src="(/static/spa/assets/[^"]+\.js)"', index)
    assert asset, "SPA entry did not reference a built JavaScript asset"
    status, asset_headers, _ = request(asset[1].decode("ascii"), headers={"Accept-Encoding": "gzip"})
    assert status == 200 and asset_headers.get("Content-Encoding") == "gzip"
    assert request("/static/market/products.png")[0] == 200
    print("SPA 200; built JavaScript 200 with gzip; catalog image 200")


def check_socket(fixture):
    status, headers, content = request(fixture["media"])
    assert status == 200 and headers["Content-Type"] == "image/jpeg" and content.startswith(b"\xff\xd8")
    print("Media 200 image/jpeg")

    url = f"wss://{HOST}:8443/ws/orders/{fixture['order']}/"
    with connect(
        url,
        ssl=TLS,
        origin=ORIGIN,
        proxy=None,
        open_timeout=10,
        additional_headers={"Cookie": f"sessionid={fixture['session']}"},
    ) as socket:
        ready = json.loads(socket.recv(timeout=7))
        assert socket.response.status_code == 101 and ready == {"type": "ready", "order": fixture["order"]}
        socket.send(json.dumps({"type": "ping"}))
        assert json.loads(socket.recv(timeout=7)) == {"type": "pong"}
        shell(
            "from market.services import add_order_note; from django.contrib.auth import get_user_model; "
            f"add_order_note(order_id={fixture['order']}, "
            f"actor=get_user_model().objects.get(pk={fixture['buyer']}), content='phase1-wss-check')"
        )
        assert json.loads(socket.recv(timeout=7)) == {"type": "order_changed", "order": fixture["order"]}
        print("WebSocket 101; ready; pong; order_changed from separate Django process")


def cleanup(fixture):
    shell(
        "from django.contrib.auth import get_user_model; from django.contrib.sessions.models import Session; "
        "from market.models import Listing, Order; "
        f"Order.objects.filter(pk={fixture['order']}).delete(); "
        f"item=Listing.objects.get(pk={fixture['listing']}); item.photo.delete(save=False); item.delete(); "
        f"get_user_model().objects.filter(pk__in={[fixture['buyer'], fixture['seller']]}).delete(); "
        f"Session.objects.filter(session_key={fixture['session']!r}).delete()"
    )


def main():
    check_http()
    fixture = json.loads(shell(CREATE_FIXTURE))
    try:
        check_socket(fixture)
    finally:
        cleanup(fixture)


if __name__ == "__main__":
    main()
