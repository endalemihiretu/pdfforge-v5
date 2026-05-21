# Dockerfile
# Build: docker build -t pdfforge .
# Run:   docker run -p 4000:4000 --env-file .env -v $(pwd)/storage:/app/storage pdfforge

FROM python:3.11-slim

# Install system dependencies: Tesseract OCR + Poppler (pdf2image)
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-eng \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies first (cached layer)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create directories
RUN mkdir -p temp/uploads temp/output storage/files

# Don't run as root
RUN useradd -m appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 4000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://localhost:4000/health')"

# Production WSGI server
CMD ["gunicorn", "server:app", \
     "--workers", "2", \
     "--threads", "4", \
     "--timeout", "120", \
     "--bind", "0.0.0.0:4000", \
     "--access-logfile", "-", \
     "--error-logfile", "-"]
