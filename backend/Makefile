.PHONY: up up-free down logs test fmt seed-reset

up:            ## API + worker + Postgres + LocalStack SQS
	docker compose up --build -d --wait
	@echo "API docs: http://localhost:8000/api/v1/docs"

up-free:       ## same stack on the free-tier queue backend (Postgres jobs table)
	QUEUE_BACKEND=postgres docker compose up --build -d --wait

down:
	docker compose down -v

logs:
	docker compose logs -f api worker

test:          ## needs the db container: `docker compose up -d db redis`
	docker compose exec -T db psql -U mounttrave -c 'select 1' >/dev/null
	DATABASE_URL=postgresql+psycopg://mounttrave:mounttrave@localhost:5432/mounttrave_test pytest -q

seed-reset:
	docker compose run --rm migrate python -m app.seed --reset
