# PDFforge v3 — AI Document Intelligence Platform

> **Extends** PDFforge v2 without breaking any existing functionality.
> All original `/api/*` endpoints remain 100% unchanged.

## What's New in v3

| Feature | v2 | v3 |
|---|---|---|
| PDF tools (merge, split, compress…) | ✅ | ✅ unchanged |
| OpenAI summarization | ✅ optional | ✅ optional |
| **Local AI (no API key)** | ❌ | ✅ HuggingFace BART/T5 |
| **PaddleOCR + PP-Structure** | ❌ | ✅ tables, layout |
| **Scanned PDF → Word** | basic | ✅ enterprise-grade |
| **Semantic search (FAISS)** | ❌ | ✅ |
| **AI Chat with PDF** | OpenAI only | ✅ local + optional OpenAI |
| **Document classification** | ❌ | ✅ zero-shot |
| **Field extraction** | ❌ | ✅ emails, dates, totals, NER |
| **PostgreSQL persistence** | ❌ | ✅ |
| **Celery background jobs** | ❌ | ✅ |

## System Requirements

- **CPU**: Intel i7 8th gen or better (no GPU needed)
- **RAM**: 16 GB recommended
- **Disk**: 30 GB (models + data)
- **Python**: 3.11

## Quick Start

```bash
# 1. System deps (Ubuntu)
sudo apt-get install -y tesseract-ocr poppler-utils libmagic1 libgl1-mesa-glx

# 2. Python setup
python -m venv venv && source venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install paddlepaddle==2.6.1
pip install -r requirements.txt

# 3. Configure
cp .env.example .env

# 4. Run (dev mode — no Redis needed)
python server.py

# 4b. Run with Celery async workers (recommended)
redis-server &
celery -A queues.celery_app worker --loglevel=info --concurrency=2 &
python server.py
```

## Docker (Full Stack)

```bash
cp .env.example .env   # edit as needed
docker-compose up --build
# Open http://localhost:4000
```

## New v2 API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/v2/upload` | Upload + persist + dispatch AI pipeline |
| GET | `/api/v2/documents` | List session documents |
| GET | `/api/v2/documents/<id>` | Document + AI results |
| GET | `/api/v2/documents/<id>/status` | Poll job status |
| DELETE | `/api/v2/documents/<id>` | GDPR delete |
| POST | `/api/v2/search` | Semantic search |
| POST | `/api/v2/chat` | Local AI chat |
| POST | `/api/v2/ocr` | Advanced OCR (PaddleOCR) |
| POST | `/api/v2/classify` | Document classification |
| POST | `/api/v2/extract` | Field extraction |
| POST | `/api/v2/convert/scanned` | Scanned PDF → DOCX |
| GET | `/api/v2/stats` | Platform stats |

## Architecture

```
Upload → Store → OCR (PaddleOCR) → Chunk → Embed (MiniLM) → FAISS
                                         → Classify (BART zero-shot)
                                         → NER (BERT)
                                         → Summarize (DistilBART)
                                         → PostgreSQL
```

## Storage

```env
STORAGE_BACKEND=local        # or s3 / r2 / minio
S3_BUCKET=your-bucket
S3_ACCESS_KEY=...
S3_SECRET_KEY=...
S3_ENDPOINT_URL=...          # blank=AWS, set for R2/MinIO
```

## Deployment

- **Docker**: `docker-compose up -d`
- **Render**: push to GitHub, render.yaml auto-detected
- **Railway**: uses Procfile
- **VPS**: docker-compose + nginx/nginx.conf for SSL

## Performance (16GB RAM)

```env
SUMMARIZER_MODEL=sshleifer/distilbart-cnn-12-6   # 300MB, fast
CHUNK_SIZE_CHARS=2000
EMBED_BATCH_SIZE=16
```

Peak RAM under load: ~2-3 GB (well within 16 GB).
