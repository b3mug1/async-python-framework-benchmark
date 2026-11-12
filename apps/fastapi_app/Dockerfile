FROM python:3.12.16-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app
WORKDIR /app
COPY requirements-runtime.lock.txt ./requirements-runtime.lock.txt
RUN python -m pip install --no-cache-dir --disable-pip-version-check --requirement requirements-runtime.lock.txt
COPY apps ./apps
EXPOSE 8000
CMD ["python", "-m", "apps.fastapi_app.main"]
