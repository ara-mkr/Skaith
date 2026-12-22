FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv==0.12.4 \
    && useradd --create-home --shell /bin/bash helix

WORKDIR /app

COPY pyproject.toml uv.lock ./
COPY helix ./helix
COPY docker-entrypoint.sh /usr/local/bin/

RUN uv sync --no-dev --frozen \
    && mkdir -p /app/data \
    && chown -R helix:helix /app

ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8000

# Starts as root only to fix folder ownership; the app itself runs as `helix`.
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["uvicorn", "helix.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
