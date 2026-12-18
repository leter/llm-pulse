FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LLM_PULSE_BIND=0.0.0.0 \
    LLM_PULSE_PORT=3001 \
    LLM_PULSE_DATA_DIR=/data

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src

RUN pip install --no-cache-dir . \
    && useradd --system --uid 10001 --no-create-home appuser \
    && mkdir -p /data \
    && chown appuser:appuser /data

VOLUME ["/data"]
USER appuser
EXPOSE 3001

ENTRYPOINT ["llm-pulse", "serve"]
