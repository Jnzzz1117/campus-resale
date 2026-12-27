#!/bin/sh
set -eu
. /site/ops/reset_metrics.sh
python manage.py migrate --noinput
if [ "${MARKET_SEED_DEMO:-0}" = 1 ]; then
    python manage.py seed_demo
fi
python manage.py collectstatic --noinput
if [ "${MARKET_PRODUCTION:-0}" = 1 ]; then
    exec uvicorn campus_market.asgi:application --host 0.0.0.0 --port 8000 --workers 2 --no-access-log --no-proxy-headers --ws websockets-sansio
fi
exec daphne -b 0.0.0.0 -p 8000 campus_market.asgi:application
