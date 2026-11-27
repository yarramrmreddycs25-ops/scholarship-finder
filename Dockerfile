FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements-lock.txt requirements-production.txt ./
RUN pip install -r requirements-production.txt
COPY . .
RUN groupadd --gid 10001 scholarship && useradd --uid 10001 --gid 10001 --no-create-home scholarship && mkdir -p /data && chown scholarship:scholarship /data
USER 10001:10001
ENV SCHOLARSHIP_DB_PATH=/data/scholarships.sqlite3 SCHOLARSHIP_BACKUP_DIR=/data/backups APP_ENV=production
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health/live',timeout=3)"
CMD ["gunicorn", "--config", "gunicorn.conf.py", "wsgi:app"]
