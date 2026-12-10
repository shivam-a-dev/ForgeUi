# syntax=docker/dockerfile:1
# ForgeUI Backend Production Image (FastAPI + LangGraph + Node/Vite + Playwright Chromium)
# Designed for Railway Docker deployments (Root Directory: apps/api)

FROM python:3.14-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:/usr/local/bin:${PATH}" \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    PLAYWRIGHT_MAX_CONCURRENCY=2 \
    FORGE_AGENT_MODE=true

WORKDIR /app

# 1. Install system utilities + Node.js 22 LTS (required for Vite builder & TS AST validator)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    gnupg \
    git \
    && mkdir -p /etc/apt/keyrings \
    && curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key \
       | gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg \
    && echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_22.x nodistro main" \
       > /etc/apt/sources.list.d/nodesource.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

# 2. Install uv for fast, deterministic Python 3.14 dependency installation
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

# 3. Install Python dependencies from pyproject.toml + uv.lock (cached layer)
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# 4. Install Playwright Chromium and its OS shared library dependencies
RUN playwright install --with-deps chromium

# 5. Pre-install warm Vite + Tailwind + React template dependencies (Linux native rollup/esbuild)
COPY vite_template/package.json ./vite_template/package.json
RUN cd /app/vite_template && npm install --no-audit --no-fund

# 6. Copy backend application source
COPY . .

# Ensure transient runtime directories exist
RUN mkdir -p /app/output /app/uploads /app/vite_bundles

EXPOSE 8000

# IMPORTANT: Use --workers 1 so in-memory RunManager SSE queues stay consistent across requests.
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --timeout-keep-alive 120 --proxy-headers --forwarded-allow-ips='*'"]
