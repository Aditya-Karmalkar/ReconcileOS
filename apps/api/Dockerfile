FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY apps/api/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && useradd --create-home --uid 10001 reconcile
COPY reconcile reconcile
COPY apps/api apps/api
COPY apps/worker apps/worker
COPY alembic.ini .
COPY migrations migrations
COPY fixtures fixtures
RUN python -m fixtures.generate
RUN chown -R reconcile:reconcile /app
USER reconcile
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["python","-m","uvicorn","apps.api.main:app","--host","0.0.0.0","--port","8000"]

