FROM ghcr.io/astral-sh/uv:0.11.20 AS uv
FROM python:3.14.4-slim-bookworm AS base
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
COPY abc_api abc_api
COPY alembic.ini .
COPY migrations migrations

FROM base AS test
RUN uv sync --locked
COPY tests tests
CMD ["pytest", "-q"]

FROM base AS runtime
USER 65534:65534
EXPOSE 8000
CMD ["uvicorn", "abc_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
