from types import SimpleNamespace
from unittest.mock import patch

from celery import states
from django.test import SimpleTestCase
from prometheus_client import REGISTRY

from .worker_metrics import serve_worker_metrics, task_failed, task_finished, task_started

TASK = "market.tasks.relay_outbox"


def sample(metric_name, **labels):
    return REGISTRY.get_sample_value(f"shiji_{metric_name}", labels) or 0


class WorkerMetricsTests(SimpleTestCase):
    def test_success_failure_and_duration_are_recorded_without_duplicate_status(self):
        task = SimpleNamespace(name=TASK)
        before_ok = sample("celery_task_total", task=TASK, status="success")
        before_bad = sample("celery_task_total", task=TASK, status="failure")
        before_duration = sample("celery_task_duration_seconds_count", task=TASK)
        task_started(task_id="test-ok")
        task_finished(task_id="test-ok", task=task, state=states.SUCCESS)
        task_started(task_id="test-failure")
        task_failed(sender=task)
        task_finished(task_id="test-failure", task=task, state=states.FAILURE)
        self.assertEqual(sample("celery_task_total", task=TASK, status="success"), before_ok + 1)
        self.assertEqual(sample("celery_task_total", task=TASK, status="failure"), before_bad + 1)
        self.assertEqual(sample("celery_task_duration_seconds_count", task=TASK), before_duration + 2)

    def test_retry_and_unknown_task_do_not_expand_status_and_task_labels(self):
        before_duration = sample("celery_task_duration_seconds_count", task="other")
        task_started(task_id="retry")
        task_finished(task_id="retry", task=SimpleNamespace(name="unknown.task"), state=states.RETRY)
        self.assertEqual(sample("celery_task_duration_seconds_count", task="other"), before_duration + 1)
        self.assertIsNone(
            REGISTRY.get_sample_value(
                "shiji_celery_task_total",
                {"task": "unknown.task", "status": "retry"},
            )
        )

    def test_worker_ready_uses_configured_port_and_registry(self):
        with (
            patch.dict("os.environ", {"WORKER_METRICS_PORT": "9911"}),
            patch("market.worker_metrics.start_http_server") as start,
        ):
            serve_worker_metrics()
        start.assert_called_once_with(9911, addr="0.0.0.0", registry=REGISTRY)
