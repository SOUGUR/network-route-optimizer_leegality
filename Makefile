# DATABASE_URL and DJANGO_SECRET_KEY must be exported (see .env.example).
.PHONY: install run migrate test bench lint format typecheck check up down

install:
	pip install -r requirements-dev.txt

migrate:
	python manage.py migrate

run:
	python manage.py runserver

test:
	pytest --ignore=tests/benchmarks

bench:
	pytest tests/benchmarks -s

lint:
	ruff check .

format:
	ruff format .

typecheck:
	mypy .

check: lint typecheck test

up:
	docker compose up --build

down:
	docker compose down
