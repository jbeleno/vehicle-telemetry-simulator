FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/uv

# The environment lives outside /app so the development volume does not hide it
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH

WORKDIR /app

COPY pyproject.toml uv.lock /app/
RUN uv sync --locked --no-dev --no-cache

COPY . /app/

USER nobody

EXPOSE 8000

# Healthcheck (HTTP endpoint /health is exposed by FastAPI)
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health').read()" || exit 1

# Compressing each message costs a third of the CPU and saves nothing on a local network
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--ws-per-message-deflate", "false"]
