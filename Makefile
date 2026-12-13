.PHONY: setup dev-api dev-worker dev-web migrate test lint typecheck build

setup:
	cd apps/api && python -m pip install -e ".[dev]"
	cd apps/web && npm install

migrate:
	cd apps/api && alembic upgrade head

dev-api:
	cd apps/api && uvicorn app.main:app --reload --port 8000

dev-worker:
	cd apps/worker && python main.py

dev-web:
	cd apps/web && npm run dev

lint:
	cd apps/api && ruff check .
	cd apps/web && npm run lint

typecheck:
	cd apps/api && mypy app
	cd apps/web && npm run typecheck

test:
	cd apps/api && pytest
	cd apps/web && npm run test

build:
	cd apps/web && npm run build
