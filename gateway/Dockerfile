FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ARG VCS_REF=unknown
ARG IMAGE_VERSION=dev
LABEL org.opencontainers.image.licenses="0BSD" \
      org.opencontainers.image.source="https://github.com/HRAshton/InternalKnowlangeBase" \
      org.opencontainers.image.revision="$VCS_REF" \
      org.opencontainers.image.version="$IMAGE_VERSION"
WORKDIR /app
COPY gateway/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --no-deps -r requirements.txt && pip check
COPY gateway/server.py gateway/context_store.py gateway/policy.py gateway/packs.py gateway/migrations.py gateway/backup.py gateway/metrics.py gateway/inspection.py gateway/web_ui.py /app/gateway/
COPY gateway/ui /app/gateway/ui
COPY LICENSE AGENTS.md /app/
COPY packs /app/packs
COPY scripts/manage_db.py /app/scripts/manage_db.py
RUN mkdir -p /data && chown 10001:10001 /data
USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 CMD ["python", "-c", "import urllib.request; urllib.request.urlopen(\"http://127.0.0.1:8080/healthz\",timeout=3).close()"]
CMD ["python", "-m", "gateway.server"]
