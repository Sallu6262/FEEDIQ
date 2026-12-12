FROM python:3.12.14-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.12.15 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-python-downloads

FROM build AS training
RUN uv sync --locked --no-dev --group orchestration --no-install-project --no-python-downloads
COPY feediq/ ./feediq/
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 HOME=/tmp PREFECT_HOME=/tmp/prefect PREFECT_SERVER_ANALYTICS_ENABLED=false
USER 65532:65532
CMD ["python", "-m", "feediq.workflow"]

FROM python:3.12.14-slim
WORKDIR /app
COPY --from=build /app/.venv .venv
COPY feediq/ ./feediq/
COPY migrations/001_sessions.sql ./migrations/
COPY reports/development_baseline.json ./reports/
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
USER 65532:65532
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "feediq.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
