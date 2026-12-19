# format-check existe separado para que cada alvo seja um único comando.
.PHONY: install lint format format-check typecheck test audit paths check

install:
	uv sync --locked

lint:
	uv run ruff check .

format-check:
	uv run ruff format --check .

format:
	uv run ruff format .

typecheck:
	uv run mypy src

test:
	uv run pytest

audit:
	uv run pip-audit

paths:
	python .github/scripts/check_allowed_paths.py --tracked

check: paths lint format-check typecheck test audit
