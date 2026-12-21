# format-check is separate so that each target is a single command.
.PHONY: install lint format format-check typecheck test audit paths hooks check

install:
	uv sync --locked

lint:
	uv run ruff check .

format-check:
	uv run ruff format --check .

format:
	uv run ruff format .

typecheck:
	uv run mypy

test:
	uv run pytest

audit:
	uv run pip-audit

paths:
	uv run --no-sync python .github/scripts/check_allowed_paths.py --tracked

# Enable the versioned git hooks in this clone (run once).
hooks:
	git config core.hooksPath .githooks

check: paths lint format-check typecheck test audit
