"""Bounded request and business telemetry for the demo and production processes."""

import hmac
import json
import logging
import os
import re
from datetime import UTC, datetime
from time import perf_counter, time
from uuid import uuid4

from django.conf import settings
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET
from prometheus_client import (
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
    multiprocess,
    values,
)

# Choose the file-backed value implementation before constructing any application metrics.
if os.environ.get("PROMETHEUS_MULTIPROC_DIR") and not values.ValueClass._multiprocess:
    values.ValueClass = values.MultiProcessValue()

BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5)
HTTP_REQUESTS = Counter("shiji_http_requests_total", "Completed HTTP requests", ["method", "view", "status"])
HTTP_DURATION = Histogram(
    "shiji_http_request_duration_seconds",
    "HTTP request duration",
    ["method", "view"],
    buckets=BUCKETS,
)
CACHE = Counter("shiji_catalog_cache_total", "Catalog cache results", ["result"])
PAYMENT = Counter("shiji_payment_events_total", "Mock payment callback results", ["outcome"])
JOURNAL = Counter("shiji_ledger_journals_total", "Committed accounting journals", ["kind"])
OUTBOX_PUBLISHED = Counter("shiji_outbox_published_total", "Fully published outbox events", ["topic"])
OUTBOX_BACKLOG = Gauge(
    "shiji_outbox_backlog", "Non-dead pending outbox events", multiprocess_mode="mostrecent"
)
OUTBOX_DEAD = Gauge("shiji_outbox_dead_letters", "Dead outbox events", multiprocess_mode="mostrecent")
RECONCILE_OK = Gauge(
    "shiji_reconcile_ok", "Last reconciliation result (1 means pass)", multiprocess_mode="mostrecent"
)
RECONCILE_TIME = Gauge(
    "shiji_reconcile_last_run_timestamp_seconds",
    "Last reconciliation Unix timestamp",
    multiprocess_mode="mostrecent",
)
EMBEDDING_REQUESTS = Counter("shiji_embedding_requests_total", "Embedding model HTTP requests", ["outcome"])
EMBEDDING_CACHE = Counter("shiji_embedding_cache_total", "Embedding cache result per input text", ["result"])
EMBEDDING_DURATION = Histogram(
    "shiji_embedding_duration_seconds", "Embedding lookup duration", buckets=(*BUCKETS, 10, 30)
)
PRICING_RECALLS = Counter("shiji_pricing_recalls_total", "Completed price recalls", ["mode"])
SELL_DRAFT_RUNS = Counter("shiji_sell_draft_runs_total", "Draft generation runs", ["engine", "outcome"])
SELL_DRAFT_DURATION = Histogram(
    "shiji_sell_draft_duration_seconds",
    "Full draft generation duration",
    ["engine"],
    buckets=(*BUCKETS, 10, 30, 60),
)
SELL_TOOL_CALLS = Counter("shiji_sell_tool_calls_total", "Executed read-only draft tools", ["tool"])
SELL_REVISIONS = Counter("shiji_sell_revisions_total", "Draft revision outcomes", ["outcome"])
SELL_TOOL_LABELS = (
    "check_policy",
    "search_similar_sales",
    "check_duplicate",
    "get_market_stats",
    "list_active_competition",
)
for engine in ("model", "fallback"):
    SELL_DRAFT_DURATION.labels(engine)
    for outcome in ("ok", "error"):
        SELL_DRAFT_RUNS.labels(engine, outcome)
for tool in (*SELL_TOOL_LABELS, "other"):
    SELL_TOOL_CALLS.labels(tool)
for outcome in ("ok", "rejected", "failed"):
    SELL_REVISIONS.labels(outcome)
OUTBOX_TOPICS = ("payment.held", "payment.released", "payment.refunded", "order.cancelled")
for metric, labels in (
    (EMBEDDING_REQUESTS, ("ok", "error")),
    (EMBEDDING_CACHE, ("hit", "miss", "bypass", "unavailable")),
    (PRICING_RECALLS, ("tfidf", "hybrid", "tfidf-fallback")),
    (CACHE, ("hit", "miss", "bypass", "unavailable")),
    (PAYMENT, ("held", "refunded", "duplicate", "ignored", "rejected")),
    (JOURNAL, ("payment", "release", "refund")),
    (OUTBOX_PUBLISHED, OUTBOX_TOPICS),
):
    for label in labels:
        metric.labels(label)

ACCESS = logging.getLogger("market.access")
REQUEST_ID = re.compile(r"(?:[0-9A-Fa-f]{32}|[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12})")
METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}
METRICS_PATH = "/metrics/"


def metrics_registry():
    if not os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        return None
    registry = CollectorRegistry()
    multiprocess.MultiProcessCollector(registry)
    return registry


def exposition():
    registry = metrics_registry()
    return generate_latest(registry) if registry is not None else generate_latest()


def observe_reconciliation(passed):
    RECONCILE_OK.set(int(passed))
    RECONCILE_TIME.set(time())


class JsonLogFormatter(logging.Formatter):
    def format(self, record):
        event = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "pid": record.process,
        }
        for key in ("request_id", "method", "path", "status", "duration_ms"):
            event[key] = getattr(record, key, None)
        if record.exc_info:
            event["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(event, ensure_ascii=False)


class ObservabilityMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        supplied = request.headers.get("X-Request-ID", "")
        request.request_id = supplied if REQUEST_ID.fullmatch(supplied) else uuid4().hex
        started = perf_counter()
        response = self.get_response(request)
        duration = perf_counter() - started
        response["X-Request-ID"] = request.request_id
        method = request.method if request.method in METHODS else "OTHER"
        if request.path_info != METRICS_PATH:
            match = request.resolver_match
            view = match.view_name if match is not None else "unmatched"
            HTTP_REQUESTS.labels(method, view, str(response.status_code)).inc()
            HTTP_DURATION.labels(method, view).observe(duration)
        ACCESS.info(
            "HTTP access",
            extra={
                "request_id": request.request_id,
                "method": method,
                "path": request.path,
                "status": response.status_code,
                "duration_ms": round(duration * 1000, 3),
            },
            exc_info=getattr(request, "_shiji_exc_info", None),
        )
        return response

    def process_exception(self, request, exception):
        request._shiji_exc_info = (type(exception), exception, exception.__traceback__)
        return None


@csrf_exempt
@require_GET
def metrics(request):
    if not settings.MARKET_METRICS:
        return HttpResponse(status=404)
    token = settings.MARKET_METRICS_TOKEN
    if token and not hmac.compare_digest(
        request.headers.get("Authorization", "").encode(), f"Bearer {token}".encode()
    ):
        return HttpResponse(status=403)
    return HttpResponse(exposition(), content_type="text/plain; version=0.0.4; charset=utf-8")
