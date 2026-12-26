#!/bin/sh
set -eu
python manage.py migrate --noinput
if [ "${MARKET_SEED_DEMO:-0}" = 1 ]; then
    python manage.py seed_demo
fi
python manage.py collectstatic --noinput
exec daphne -b 0.0.0.0 -p 8000 campus_market.asgi:application
