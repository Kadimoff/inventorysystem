FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# requirements.lock pins every package (transitive too) to the versions the tests run against
COPY requirements.txt requirements.lock /app/
RUN python -m pip install --upgrade pip && \
    python -m pip install -r /app/requirements.lock

COPY . /app

# volume mount points exist in the image, so fresh named volumes are owned by appuser
RUN useradd --create-home --shell /bin/bash appuser && \
    mkdir -p /app/staticfiles /app/media /app/private_media && \
    chmod +x /app/deploy/entrypoint.sh && \
    chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

ENTRYPOINT ["/app/deploy/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "120"]
