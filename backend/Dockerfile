# backend/Dockerfile: the recipe for the backend image.

# Start from an official, small Python image.
FROM python:3.12-slim

# Don't create .pyc files, and print logs immediately (no buffering).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/app/.cache/huggingface

# All following commands run inside /app.
WORKDIR /app

# 1) Install packages first. Docker caches each step, so if only YOUR code changes later,
#    this slow step is reused instead of reinstalling everything.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 2) Create a normal (non-root) user and the folders it needs.
RUN useradd --create-home appuser \
    && mkdir -p /app/data/uploads /app/.cache \
    && chown -R appuser:appuser /app

# Everything from here runs as appuser, not as root.
USER appuser

# 3) Download both models INTO the image, so the container starts fast and works offline.
RUN python -c "from sentence_transformers import SentenceTransformer, CrossEncoder; \
SentenceTransformer('all-MiniLM-L6-v2'); \
CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')"

# 4) Copy your code last (it changes most often).
COPY --chown=appuser:appuser . .

# Document that the app listens on port 8000.
EXPOSE 8000

# Start the server. --proxy-headers: trust nginx's X-Forwarded-For header,
# so the rate limiter sees each visitor's real IP instead of nginx's.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]