FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY gateway/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY gateway/server.py gateway/policy.py /app/gateway/
COPY AGENTS.md /app/AGENTS.md
COPY skills /app/skills
COPY templates /app/templates
# The host must provision a token readable by UID 10001, e.g. with a host ACL.
USER 10001:10001
EXPOSE 8080
CMD ["python", "-m", "gateway.server"]
