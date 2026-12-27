"""Celery task telemetry with a private worker scrape server."""

import os
from time import perf_counter

from celery import signals, states
from prometheus_client import REGISTRY, Counter, Histogram, start_http_server

from .observability import BUCKETS, metrics_registry

TASKS = {
    "market.tasks.expire_reservations",
    "market.tasks.relay_outbox",
    "market.tasks.reconcile_ledger_task",
}
DURATION = Histogram(
    "shiji_celery_task_duration_seconds",
    "Celery task invocation duration",
    ["task"],
    buckets=BUCKETS,
)
OUTCOME = Counter("shiji_celery_task_total", "Finished Celery tasks", ["task", "status"])
for task_name in (*sorted(TASKS), "other"):
    DURATION.labels(task_name)
    for outcome in ("success", "failure"):
        OUTCOME.labels(task_name, outcome)
_starts = {}


def label(task):
    name = getattr(task, "name", "")
    return name if name in TASKS else "other"


def serve_worker_metrics(**kwargs):
    registry = metrics_registry()
    start_http_server(
        int(os.environ.get("WORKER_METRICS_PORT", "9101")),
        addr="0.0.0.0",
        registry=registry if registry is not None else REGISTRY,
    )


@signals.task_prerun.connect
def task_started(task_id=None, **kwargs):
    if task_id is not None:
        _starts[task_id] = perf_counter()


@signals.task_postrun.connect
def task_finished(task_id=None, task=None, state=None, **kwargs):
    started = _starts.pop(task_id, None)
    name = label(task)
    if started is not None:
        DURATION.labels(name).observe(perf_counter() - started)
    if state == states.SUCCESS:
        OUTCOME.labels(name, "success").inc()


@signals.task_failure.connect
def task_failed(sender=None, **kwargs):
    OUTCOME.labels(label(sender), "failure").inc()
