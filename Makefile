.PHONY: dev test demo lint fmt check

export PYTHONPATH := src

dev:
	uv run uvicorn gateway.app:app --reload --port 8000

test:
	uv run pytest

demo:
	uv run python scripts/demo.py

lint:
	uv run ruff check .
	uv run python scripts/check_no_float.py

fmt:
	uv run ruff format .
	uv run ruff check --fix .

check: lint test demo
