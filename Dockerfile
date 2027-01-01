# Stage 1: Build React 19 + Vite frontend
FROM node:22-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci
COPY frontend/ ./
COPY src/opportunity_radar/search_rules.json /app/src/opportunity_radar/search_rules.json
RUN npm run build

# Stage 2: Lightweight Python 3.12 + uv runtime
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_SYSTEM_PYTHON=1 \
    OPPORTUNITY_RADAR_DATABASE_URL=sqlite:////app/data/opportunity_radar.db

WORKDIR /app
RUN pip install --no-cache-dir uv && useradd -m -u 1000 radar

COPY pyproject.toml uv.lock README.md ./
COPY src/ ./src/
COPY config/ ./config/
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

RUN uv sync --frozen --no-editable --no-dev && mkdir -p /app/data && chown -R radar:radar /app

ENV PATH="/app/.venv/bin:$PATH" OPPORTUNITY_RADAR_ROOT=/app
USER radar
EXPOSE 8010

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:8010/api/v1/health', timeout=3)" || exit 1

CMD ["uvicorn", "opportunity_radar.docker_console:app", "--no-proxy-headers", "--no-access-log", "--host", "0.0.0.0", "--port", "8010"]
