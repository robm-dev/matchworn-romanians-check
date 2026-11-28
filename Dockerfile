FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY mws_monitor/ mws_monitor/
COPY config/ config/
COPY examples/ examples/

EXPOSE 8000
CMD ["python", "-m", "mws_monitor", "serve", "--host", "0.0.0.0", "--port", "8000"]
