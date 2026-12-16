.PHONY: up down seed run test test-full dbt-test metabase-setup logs

up:
	python scripts/tasks.py up

down:
	python scripts/tasks.py down

seed:
	python scripts/tasks.py seed

run:
	python scripts/tasks.py run

test:
	python scripts/tasks.py test

test-full:
	python scripts/tasks.py test-full

dbt-test:
	python scripts/tasks.py dbt-test

metabase-setup:
	python scripts/tasks.py metabase-setup

logs:
	python scripts/tasks.py logs
