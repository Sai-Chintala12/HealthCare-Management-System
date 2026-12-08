FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-dev.txt ./
ARG INSTALL_DEV=false
RUN pip install --no-cache-dir -r requirements.txt \
    && if [ "$INSTALL_DEV" = "true" ]; then pip install --no-cache-dir -r requirements-dev.txt; fi

COPY . .

RUN useradd --system --create-home appuser \
    && mkdir -p /data/uploads \
    && chown -R appuser /app /data
USER appuser

EXPOSE 5000
CMD ["sh", "-c", "flask --app run db upgrade && exec gunicorn -b 0.0.0.0:5000 --workers 2 --threads 4 --timeout 90 run:app"]