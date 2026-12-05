# One image shared by the API and the pipelines worker.
# The virtualenv lives outside /app so compose can bind-mount source over /app for live reload.
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

# Third-party dependencies first, so source edits don't invalidate this layer.
COPY pyproject.toml uv.lock ./
COPY models/pyproject.toml models/pyproject.toml
COPY api/pyproject.toml api/pyproject.toml
COPY pipelines/pyproject.toml pipelines/pyproject.toml
RUN uv sync --locked --all-packages --no-install-workspace

COPY models models
COPY api api
COPY pipelines pipelines
RUN uv sync --locked --all-packages
