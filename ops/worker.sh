#!/bin/sh
set -eu
. /site/ops/reset_metrics.sh
exec celery -A campus_market.celery:app worker --loglevel=INFO --concurrency=2
