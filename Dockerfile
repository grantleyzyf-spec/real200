FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml README.md LICENSE server.json ./
COPY real200 ./real200

RUN pip install --no-cache-dir --no-deps . \
    && useradd --create-home --shell /usr/sbin/nologin mcpuser

USER mcpuser

ENTRYPOINT ["real200-mcp"]
