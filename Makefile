ifeq ($(OS),Windows_NT)
PYTHON ?= ./.venv/Scripts/python.exe
else
PYTHON ?= ./.venv/bin/python
endif

.PHONY: lint format test test-mysql cov up down bench eval

lint:
	$(PYTHON) -m ruff check .

format:
	$(PYTHON) -m ruff format .

test:
	$(PYTHON) manage.py test market

test-mysql:
	docker compose exec -T web python manage.py test market

cov:
	$(PYTHON) -m coverage run --source=market,campus_market manage.py test market
	$(PYTHON) -m coverage report

up:
	docker compose --profile model up -d --build --wait

down:
	docker compose --profile model down

bench:
	$(PYTHON) ops/bench_catalog.py --workers 8 --requests 1000 --rounds 3 --output .tmp/catalog-local.json

eval:
	docker compose exec -T web python manage.py eval_sell_agent
	docker compose exec -T web python -m ops.eval_pricing
