.PHONY: bootstrap api web db-up db-down lint test check

bootstrap:
	uv sync --locked
	cd apps/web && npm ci
	$(MAKE) db-up
	uv run --locked alembic upgrade head

api:
	uv run --locked uvicorn supportpilot_ai.main:app --reload --host 127.0.0.1 --port 8000

web:
	cd apps/web && npm run dev

db-up:
	docker compose up -d --wait postgres

db-down:
	docker compose down

lint:
	uv run --locked ruff check .
	uv run --locked ruff format --check .
	uv run --locked mypy src
	cd apps/web && npm run lint

test:
	uv run --locked pytest -q
	cd apps/web && npm test

check: lint test
	uv run --locked python scripts/check_database.py
	uv run --locked alembic check
	cd apps/web && npm run build
