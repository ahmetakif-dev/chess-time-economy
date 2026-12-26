FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Stockfish engine + libgomp1 (required by LightGBM on slim Debian images)
RUN apt-get update && apt-get install -y --no-install-recommends \
    stockfish \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY api/requirements.txt ./api/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r api/requirements.txt

COPY api/main.py ./api/main.py
COPY fetch_data.py time_economy.py ./
COPY cache/difficulty_model.txt* ./cache/

EXPOSE 8001

CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8001}"]
