FROM python:3.11-slim

LABEL maintainer="PDFforge"
LABEL description="PDFforge v3 — AI Document Intelligence Platform"

# ── System dependencies ───────────────────────────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-eng \
    tesseract-ocr-osd \
    poppler-utils \
    libmagic1 \
    libgl1-mesa-glx \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender-dev \
    libgomp1 \
    wget \
    curl \
    && rm -rf /var/lib/apt/lists/*

# ── Work directory ────────────────────────────────────────────────────────────
WORKDIR /app

# ── Python deps ───────────────────────────────────────────────────────────────
COPY requirements.txt .

# PyTorch CPU-only (saves ~2GB vs full install)
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

# PaddlePaddle CPU
RUN pip install --no-cache-dir paddlepaddle==2.6.1 -f \
    https://www.paddlepaddle.org.cn/whl/linux/mkl/avx/stable.html \
    || pip install --no-cache-dir paddlepaddle==2.6.1

# Remaining deps
RUN pip install --no-cache-dir -r requirements.txt

# ── Pre-download models at build time (bakes into image, avoids cold start) ──
# Comment out if you want smaller image + runtime download
RUN python -c "\
from sentence_transformers import SentenceTransformer; \
SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2');" \
    || echo "Model pre-download skipped"

# ── Application files ─────────────────────────────────────────────────────────
COPY . .

# ── Runtime directories ───────────────────────────────────────────────────────
RUN mkdir -p temp/uploads temp/output storage/files storage/faiss

# ── Environment defaults ──────────────────────────────────────────────────────
ENV FLASK_ENV=production \
    PORT=4000 \
    STORAGE_BACKEND=local \
    MAX_FILE_SIZE_MB=50 \
    USE_PADDLE_OCR=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

EXPOSE 4000

# ── Entrypoint: gunicorn ──────────────────────────────────────────────────────
CMD ["gunicorn", \
     "--bind", "0.0.0.0:4000", \
     "--workers", "2", \
     "--threads", "4", \
     "--timeout", "300", \
     "--worker-class", "sync", \
     "--max-requests", "500", \
     "--max-requests-jitter", "50", \
     "--log-level", "info", \
     "server:app"]
