# Production image for AWS (PLAN.md §7, M3): the API, with the built React app served by FastAPI from /app/web.
# Local development uses backend/Dockerfile and Vite instead (docker-compose.yml).
#
#   docker build --platform linux/arm64 -t pa-autofill .

FROM node:24-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /uvx /bin/

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    WEB_DIR=/app/web

# Liberation Sans, embedded in filled PDFs (app/fill/pdf.py).
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev
COPY backend/ ./
COPY --from=web /web/dist ./web

RUN useradd --system --uid 10001 app
USER app

EXPOSE 8000
# Ingestion is one synchronous request that can run for minutes. Keep-alive outlasts the load balancer's idle
# timeout (infra/scripts/set-idle-timeout.sh) so the ALB, not uvicorn, closes idle connections.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --timeout-keep-alive 1230 --proxy-headers --forwarded-allow-ips '*'"]
