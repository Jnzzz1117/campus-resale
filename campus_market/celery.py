import os

from celery import Celery, signals

from market.worker_metrics import serve_worker_metrics

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "campus_market.settings")
app = Celery("shiji")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
signals.worker_ready.connect(serve_worker_metrics)
