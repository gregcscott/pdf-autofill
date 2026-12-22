.PHONY: help up up-fake down logs seed test forms eval eval-replay migrate psql reset-db

help:  ## List targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

up:  ## Build and start db, api and web (http://localhost:5173)
	docker compose up -d --build
	@echo "Web: http://localhost:5173   API docs: http://localhost:8000/docs"

up-fake:  ## Like up, but uploads are labeled from tooltips with no Anthropic API calls
	LLM_MODE=fake docker compose up -d --build
	@echo "Web: http://localhost:5173 (labeling is fake: no API calls)"

down:  ## Stop everything (data is kept)
	docker compose down

logs:  ## Follow api and web logs
	docker compose logs -f api web

seed:  ## Load the canonical schema, 2 test clinics and their synthetic patients (safe to rerun)
	docker compose run --rm api python -m app.seed

test:  ## Run backend tests (uses a separate autofill_test database)
	docker compose run --rm api pytest -q

forms:  ## Download sample payer forms into samples/forms/pdfs and rebuild manifest.json
	docker compose run --rm --no-deps api python scripts/fetch_sample_forms.py --dir /samples/forms

eval:  ## PAID: label the sample forms that have answer keys with Claude and score them (asks first)
	docker compose run --rm api python -m app.eval

eval-replay:  ## Free: score the saved labeling runs in backend/tests/fixtures/labeling
	docker compose run --rm api python -m app.eval --replay

migrate:  ## Apply database migrations
	docker compose run --rm api alembic upgrade head

psql:  ## Open psql on the app database
	docker compose exec db psql -U autofill -d autofill

reset-db:  ## Delete all database data, then migrate and seed again
	docker compose down -v --remove-orphans
	docker compose up -d --build
	$(MAKE) seed
