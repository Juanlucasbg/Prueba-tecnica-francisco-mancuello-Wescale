PY ?= python3
COMPOSE ?= docker compose
export DATABASE_URL ?= postgresql://forge:forge@localhost:5432/forge

setup:
	$(COMPOSE) up -d
	@until $(COMPOSE) exec -T db pg_isready -U forge >/dev/null 2>&1; do sleep 1; done
	$(PY) -m pip install -q -e . pytest
	$(PY) scripts/migrate.py

seed:
	$(PY) scripts/enqueue.py --seed

worker:
	$(PY) scripts/run_worker.py

once:
	$(PY) scripts/run_once.py

review:
	$(PY) scripts/review.py list

test:
	$(PY) -m pytest -q

reset:
	$(COMPOSE) down -v

.PHONY: setup seed worker once review test reset
