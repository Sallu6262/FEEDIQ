FROM python:3.12.14-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.12.15 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-python-downloads

FROM python:3.12.14-slim
WORKDIR /app
COPY --from=build /app/.venv .venv
COPY feediq/__init__.py feediq/api.py feediq/audit.py feediq/bundle.py feediq/features.py ./feediq/
COPY reports/development_baseline.json ./reports/
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
USER 65532:65532
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "feediq.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
