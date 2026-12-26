FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    PULSE_DATABASE_PATH=/data/pulse.db

WORKDIR /app

COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt \
    && useradd --system --uid 10001 --create-home pulse \
    && mkdir -p /data \
    && chown -R pulse:pulse /app /data

COPY --chown=pulse:pulse src ./src
COPY --chown=pulse:pulse scripts ./scripts

USER 10001:10001
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/ready', timeout=3)" || exit 1

CMD ["uvicorn", "pulse.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
