# PayShield shortcuts. Everything runs inside Docker, so nothing is installed on your Mac.
# Usage: make <target>     e.g. make up, make test, make train

API = docker compose exec api

.DEFAULT_GOAL := help
.PHONY: help up down restart logs ps build migrate migration db-shell test data train thresholds train-returns train-all seed benchmark shell

help:            ## show this list
	@grep -E "^[a-z-]+:.*## " $(MAKEFILE_LIST) | awk -F":.*## " '{printf "  make %-15s %s\n", $$1, $$2}'

up:              ## start database, API and website
	docker compose up -d
	@echo "Website: http://localhost:5173   API docs: http://localhost:8000/docs"
down:            ## stop everything (data is kept)
	docker compose down
restart:         ## restart the API (e.g. after changing config/*.yaml)
	docker compose restart api
logs:            ## follow the API logs
	docker compose logs -f api
ps:              ## show running containers
	docker compose ps
build:           ## rebuild the API image (after changing requirements.txt)
	docker compose build api && docker compose up -d

migrate:         ## apply database migrations
	$(API) python scripts/migrate.py
migration:       ## create a migration from model changes: make migration m="add x table"
	$(API) alembic revision --autogenerate -m "$(m)"
db-shell:        ## open psql inside the database container
	docker compose exec db sh -c 'psql -U $$POSTGRES_USER -d $$POSTGRES_DB'

test:            ## run all backend tests
	$(API) pytest -q

data:            ## preview the synthetic payment data
	$(API) python scripts/generate_data.py
train:           ## train the fraud models (settings: config/training.yaml)
	$(API) python scripts/train_model.py
thresholds:      ## choose approve/review/block thresholds by rupee cost
	$(API) python scripts/choose_thresholds.py
train-returns:   ## train the returns-abuse model
	$(API) python scripts/train_returns_model.py
train-all: train thresholds train-returns restart  ## retrain everything and reload the API

seed:            ## fill the demo with 500 payments and 15 chargebacks
	curl -s -X POST localhost:8000/api/simulate -H "content-type: application/json" -d '{"count": 500}' && echo
	curl -s -X POST localhost:8000/api/chargebacks/simulate -H "content-type: application/json" -d '{"count": 15}' && echo
benchmark:       ## time 200 predictions (p50 / p95 latency)
	curl -s -X POST "localhost:8000/api/evidence/benchmark?runs=200" && echo
shell:           ## open a shell inside the API container
	$(API) bash
