# Development image: ruff, mypy, pytest and PySpark in a Linux environment that does not
# depend on the host. The code is mounted read-only at run time (see `make docker-check`).
# Base images are pinned by digest (verified with `docker buildx imagetools inspect`).
# Dependabot proposes new digests.

FROM ghcr.io/astral-sh/uv:0.13.14@sha256:c27ad011934a5ce853963fef628d402706dac38f6621bf9ccdae416e8fb225e8 AS uv

FROM python:3.12-slim-trixie@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14 AS deps
COPY --from=uv /uv /usr/local/bin/uv
# The environment lives outside the folder that is mounted at run time, so no Linux .venv
# appears in the host checkout.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /build
COPY pyproject.toml uv.lock ./
# --locked: install exactly what uv.lock records (hashes included). The project itself is
# not installed; the mounted source is found through PYTHONPATH.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project

FROM python:3.12-slim-trixie@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14 AS dev
# JDK 21 is what Databricks Runtime 19 uses; PySpark 4.3 supports Java 17, 21 and 25.
# git is used by the tests of the path checker.
RUN apt-get update \
    && apt-get install --no-install-recommends --yes openjdk-21-jre-headless git \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home --shell /usr/sbin/nologin pipetec
COPY --from=uv /uv /usr/local/bin/uv
COPY --from=deps /opt/venv /opt/venv
# Writable caches live in /tmp, because the workspace is read-only.
ENV PATH="/opt/venv/bin:${PATH}" \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_CACHE_DIR=/tmp/uv-cache \
    PYTHONPATH=/workspace/src \
    PYTHONPYCACHEPREFIX=/tmp/pycache \
    RUFF_CACHE_DIR=/tmp/ruff-cache \
    MYPY_CACHE_DIR=/tmp/mypy-cache \
    PYTEST_ADDOPTS="-o cache_dir=/tmp/pytest-cache"
USER pipetec
WORKDIR /workspace
CMD ["pytest"]
