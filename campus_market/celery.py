import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "campus_market.settings")
app = Celery("shiji")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
