FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LLM_PULSE_BIND=0.0.0.0 \
    LLM_PULSE_PORT=3001

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src

RUN pip install --no-cache-dir . \
    && useradd --system --uid 10001 --no-create-home appuser

USER appuser
EXPOSE 3001

ENTRYPOINT ["llm-pulse", "serve"]
