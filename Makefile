.PHONY: up down reset logs seed test cov lint fmt migrate revision shell psql

TEST_DB = postgresql+asyncpg://rides:rides@db:5432/rides_test

up:        ## Start Postgres + API (http://localhost:8000/docs)
	docker compose up -d --build

down:
	docker compose down

reset:     ## Delete all data
	docker compose down -v

logs:
	docker compose logs -f api

seed:      ## Admin user + sample stations
	docker compose exec api python -m scripts.seed

test:      ## Full test suite against the test database
	docker compose exec -e DATABASE_URL=$(TEST_DB) api pytest -q

cov:       ## Tests with a coverage report
	docker compose exec -e DATABASE_URL=$(TEST_DB) api pytest -q --cov=app --cov-report=term-missing

lint:
	docker compose exec api ruff check app tests scripts

fmt:
	docker compose exec api ruff format app tests scripts

migrate:
	docker compose exec api alembic upgrade head

revision:  ## New migration: make revision m="add column x"
	docker compose exec api alembic revision --autogenerate -m "$(m)"

shell:
	docker compose exec api bash

psql:
	docker compose exec db psql -U rides -d rides
