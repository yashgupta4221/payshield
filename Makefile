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

# ---- Real data track (IEEE-CIS). Raw CSVs go in backend/data/raw/ieee-cis/
.PHONY: ieee-check ieee-prepare ieee-eda ieee-experiments ieee-thresholds ieee-evaluate ieee-analysis ieee-all
ieee-check:       ## real data: check the raw Kaggle files
	$(API) python scripts/ieee_pipeline.py check
ieee-prepare:     ## real data: CSV -> parquet, 70/15/15 time split
	$(API) python scripts/ieee_pipeline.py prepare
ieee-eda:         ## real data: EDA + time-split report
	$(API) python scripts/ieee_pipeline.py eda
ieee-experiments: ## real data: every LR / CatBoost experiment (several minutes)
	$(API) python scripts/ieee_pipeline.py experiments
ieee-thresholds:  ## real data: cheapest thresholds on validation
	$(API) python scripts/ieee_pipeline.py thresholds
ieee-evaluate:    ## real data: the ONE held-out test run (refuses a second time)
	$(API) python scripts/ieee_pipeline.py evaluate
ieee-analysis:    ## real data: what didn't work
	$(API) python scripts/ieee_pipeline.py analysis
ieee-all:         ## real data: everything EXCEPT the held-out test
	$(API) python scripts/ieee_pipeline.py all
