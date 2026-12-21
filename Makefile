# format-check is separate so that each target is a single command.
.PHONY: install lint format format-check typecheck test audit paths hooks check docker-build docker-check

# Code goes in read-only; the environment is in the image, outside the mounted folders, so the
# host gets no Linux .venv. Only the folders the checks need are mounted (never .env or .git).
DOCKER_RUN = docker run --rm --cap-drop=ALL --security-opt=no-new-privileges \
	-v "$(CURDIR)/src:/workspace/src:ro" -v "$(CURDIR)/tests:/workspace/tests:ro" \
	-v "$(CURDIR)/.github/scripts:/workspace/.github/scripts:ro" \
	-v "$(CURDIR)/pyproject.toml:/workspace/pyproject.toml:ro" pipetec-dev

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

docker-build:
	docker build --target dev --tag pipetec-dev .

docker-check:
	$(DOCKER_RUN) sh -c "set -e; ruff check .; ruff format --check .; mypy; pytest"
