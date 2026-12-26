FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH

# Hugging Face Spaces runs containers as non-root UID 1000
RUN useradd -m -u 1000 user

WORKDIR /app

# Stockfish engine + libgomp1 (required by LightGBM on slim Debian images)
RUN apt-get update && apt-get install -y --no-install-recommends \
    stockfish \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY api/requirements.txt ./api/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r api/requirements.txt

COPY --chown=user:user api/main.py ./api/main.py
COPY --chown=user:user fetch_data.py time_economy.py ./
COPY --chown=user:user cache/difficulty_model.txt* ./cache/

RUN mkdir -p /app/cache && chown -R user:user /app

USER user

EXPOSE 7860

CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
