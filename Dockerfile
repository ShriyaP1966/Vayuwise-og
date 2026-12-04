FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=7860

# libgomp is LightGBM's OpenMP runtime.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1000 app

WORKDIR /app
COPY requirements.txt .
# Runtime dependencies only: everything above the "Testing and quality" block.
RUN sed '/^# Testing and quality/,$d' requirements.txt > runtime.txt \
    && pip install -r runtime.txt

COPY --chown=app:app vayuwise ./vayuwise
COPY --chown=app:app models ./models
COPY --chown=app:app reports ./reports
COPY --chown=app:app web ./web

USER app
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
    CMD python -c "import urllib.request,os; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/api/v1/health', timeout=4)"

CMD ["sh", "-c", "uvicorn vayuwise.api:app --host 0.0.0.0 --port ${PORT} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
