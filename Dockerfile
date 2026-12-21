FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 WEB_DIR=/app/web
# Two malloc arenas instead of 8 per core: with the replay builds of several threads glibc otherwise keeps far more memory than is in use (api/heavy.py, 2026-12-21).
ENV MALLOC_ARENA_MAX=2
WORKDIR /app

COPY pyproject.toml ./
COPY src ./src
# The site itself is served by Cloudflare Pages (PAGES_URL is set on both services): the server only looks at which card images exist and reads the price badge
# geometry (replay/view.py), so only those folders go into the image (264 MB of web/ -> 53 MB; Artifact Registry is billed per GB stored, 2026-12-06).
# A service without PAGES_URL would need the whole web/ copied again.
COPY web/cards ./web/cards
COPY web/cards_large ./web/cards_large
COPY web/price_badges ./web/price_badges
RUN pip install --no-cache-dir ".[gcp]"

RUN useradd --create-home appuser
USER appuser

# Cloud Run provides $PORT
CMD ["sh", "-c", "exec uvicorn ark_nova.api.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
