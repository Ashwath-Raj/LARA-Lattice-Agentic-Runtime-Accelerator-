FROM node:24-bookworm-slim AS workbench
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm AS runtime
ARG LARA_ADAPTERS=base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ENVIRONMENT=production \
    PORT=8080 \
    LARA_DATA_DIR=/var/lib/lara
WORKDIR /app
COPY requirements*.txt ./
RUN set -eu; \
    case "$LARA_ADAPTERS" in \
      base) set -- ;; \
      portable|google) set -- -r "requirements-$LARA_ADAPTERS.txt" ;; \
      all) set -- -r requirements-cloud.txt ;; \
      *) echo "Use LARA_ADAPTERS=base, portable, google or all" >&2; exit 2 ;; \
    esac; \
    python -m pip install --disable-pip-version-check --no-cache-dir -r requirements.txt "$@" && \
    groupadd -g 10001 lara && \
    useradd -u 10001 -g lara -s /usr/sbin/nologin -d /var/lib/lara lara && \
    install -d -m 0700 -o lara -g lara /var/lib/lara

COPY backend/ ./backend/
COPY data/ ./data/
COPY prompts/ ./prompts/
COPY scripts/*.py ./scripts/
COPY --from=workbench /build/backend/app/static/ ./backend/app/static/

USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.getenv('PORT', '8080') + '/health/live', timeout=3).close()"
CMD ["sh", "-c", "exec python -m uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8080} --no-access-log"]
