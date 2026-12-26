FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY gateway/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY gateway/server.py gateway/legacy_server.py gateway/context_store.py gateway/policy.py /app/gateway/
COPY AGENTS.md /app/AGENTS.md
COPY skills /app/skills
COPY templates /app/templates
COPY legacy/AGENTS.md /app/legacy/AGENTS.md
COPY legacy/skills /app/legacy/skills
COPY legacy/templates /app/legacy/templates
RUN mkdir -p /data && chown 10001:10001 /data
USER 10001:10001
EXPOSE 8080
CMD ["python", "-m", "gateway.server"]
