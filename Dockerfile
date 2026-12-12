# Stage 1: Test stage (Quality Gate)
FROM python:3.11-slim AS test
WORKDIR /build
COPY app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
RUN pytest -v app/tests

# Stage 2: Runtime stage (Non-root user uid 10001)
FROM python:3.11-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=prod \
    MODEL_VERSION=v2-multistage \
    MODEL_DIR=app/models \
    DATABASE_URL=sqlite:///data/app.db

RUN groupadd -g 10001 appuser && \
    useradd -u 10001 -g 10001 -m -s /bin/sh appuser

WORKDIR /srv
RUN mkdir -p /srv/data && chown -R 10001:10001 /srv/data
COPY --from=test /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=test /usr/local/bin /usr/local/bin
COPY --from=test --chown=10001:10001 /build/app ./app

USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
