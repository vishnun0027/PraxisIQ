# syntax=docker/dockerfile:1
# Multi-arch (linux/arm64 + linux/amd64). Built natively on the OCI A1 (ARM) VM.

FROM ghcr.io/astral-sh/uv:0.11 AS uv

FROM python:3.12-slim-bookworm

ARG TARGETARCH
ARG SUPERCRONIC_VERSION=v0.2.52

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH=/app \
    HF_HOME=/home/app/.cache/huggingface \
    TZ=UTC

COPY --from=uv /uv /usr/local/bin/uv

# supercronic: cron for containers (runs the scheduled jobs)
ADD --chmod=755 \
    https://github.com/aptible/supercronic/releases/download/${SUPERCRONIC_VERSION}/supercronic-linux-${TARGETARCH} \
    /usr/local/bin/supercronic

WORKDIR /app

# Dependencies first (cached layer), pinned by uv.lock
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Then the project itself (imported as `src.*`, hence PYTHONPATH=/app)
COPY README.md ./
COPY src ./src
COPY config ./config
RUN uv sync --frozen --no-dev

# Non-root user; HF model cache lives on a named volume; logs/ must be writable
RUN useradd --create-home --uid 10001 app \
    && mkdir -p /home/app/.cache/huggingface /app/logs \
    && chown -R app:app /home/app /app/logs
USER app

EXPOSE 8087

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8087/health', timeout=4)" || exit 1

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8087"]
