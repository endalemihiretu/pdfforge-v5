"""
queues/celery_app.py
Celery application instance and all background tasks.

Workers:
  celery -A queues.celery_app worker --loglevel=info --concurrency=2

Beat scheduler (periodic tasks):
  celery -A queues.celery_app beat --loglevel=info

Queue design:
  - high    : OCR, thumbnails (user-facing, fast)
  - default : AI pipeline, embeddings (background)
  - low     : cleanup, archiving
"""
from __future__ import annotations
import os
import logging
from datetime import datetime, timezone
from celery import Celery
from celery.schedules import crontab
from kombu import Queue

logger = logging.getLogger(__name__)

REDIS_URL   = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
BROKER_URL  = os.environ.get("CELERY_BROKER_URL", REDIS_URL)
RESULT_URL  = os.environ.get("CELERY_RESULT_BACKEND", REDIS_URL)


# ─── Celery instance ──────────────────────────────────────────────────────────

def make_celery() -> Celery:
    app = Celery("pdfforge", broker=BROKER_URL, backend=RESULT_URL)
    app.conf.update(
        task_serializer        = "json",
        result_serializer      = "json",
        accept_content         = ["json"],
        timezone               = "UTC",
        enable_utc             = True,
        worker_prefetch_multiplier = 1,   # prevent memory spikes on CPU
        task_acks_late         = True,
        task_reject_on_worker_lost = True,
        task_routes = {
            "queues.celery_app.run_ocr_task":         {"queue": "high"},
            "queues.celery_app.run_thumbnail_task":   {"queue": "high"},
            "queues.celery_app.run_ai_pipeline_task": {"queue": "default"},
            "queues.celery_app.run_embed_task":       {"queue": "default"},
            "queues.celery_app.run_cleanup_task":     {"queue": "low"},
        },
        task_queues = (
            Queue("high",    routing_key="high"),
            Queue("default", routing_key="default"),
            Queue("low",     routing_key="low"),
        ),
        task_default_queue = "default",
        # Beat schedule for periodic jobs
        beat_schedule = {
            "cleanup-expired-docs": {
                "task":     "queues.celery_app.run_cleanup_task",
                "schedule": crontab(hour=2, minute=0),   # nightly at 2AM UTC
            },
        },
    )
    return app


celery = make_celery()


# ─── Helper: update job status in DB ─────────────────────────────────────────

def _update_job(job_id: str, status: str, error: str | None = None,
                result: dict | None = None, progress: int | None = None):
    """Update ProcessingJob row. Import inside function to avoid circular imports."""
    try:
        from models import ProcessingJob, db, JobStatus
        from extensions import get_db_session
        with get_db_session() as session:
            job = session.get(ProcessingJob, job_id)
            if not job:
                return
            job.status = JobStatus(status)
            if error:
                job.error_msg = error
            if result:
                job.result = result
            if progress is not None:
                job.progress = progress
            if status == "running" and not job.started_at:
                job.started_at = datetime.now(timezone.utc)
            if status in ("success", "failed"):
                job.finished_at = datetime.now(timezone.utc)
            session.commit()
    except Exception as e:
        logger.error("Failed to update job %s: %s", job_id, e)


def _update_doc(doc_id: str, **kwargs):
    """Update Document row fields."""
    try:
        from models import Document
        from extensions import get_db_session
        with get_db_session() as session:
            doc = session.get(Document, doc_id)
            if not doc:
                return
            for k, v in kwargs.items():
                if hasattr(doc, k):
                    setattr(doc, k, v)
            session.commit()
    except Exception as e:
        logger.error("Failed to update document %s: %s", doc_id, e)


# ─── Task: OCR ────────────────────────────────────────────────────────────────

@celery.task(bind=True, max_retries=3, default_retry_delay=30)
def run_ocr_task(self, document_id: str, job_id: str,
                 storage_key: str, extract_tables: bool = False):
    """
    Background OCR job.
    Reads PDF from storage, runs advanced OCR, saves text to Document.
    """
    _update_job(job_id, "running", progress=5)
    try:
        from storage.storage_service import get_storage
        from ocr.advanced_ocr import ocr_pdf_full
        from models import DocStatus

        pdf_bytes = get_storage().download(storage_key)
        _update_job(job_id, "running", progress=20)

        result = ocr_pdf_full(pdf_bytes, extract_tables=extract_tables)
        _update_job(job_id, "running", progress=80)

        _update_doc(document_id,
                    ocr_text=result["text"],
                    detected_language=result["language"],
                    word_count=len(result["text"].split()),
                    status=DocStatus.READY)

        _update_job(job_id, "success", progress=100,
                    result={"chars": len(result["text"]),
                            "language": result["language"],
                            "tables": len(result["tables"])})
        logger.info("OCR completed for %s", document_id)
        return {"status": "ok", "document_id": document_id}

    except Exception as exc:
        logger.error("OCR task failed for %s: %s", document_id, exc)
        _update_job(job_id, "failed", error=str(exc))
        _update_doc(document_id, processing_error=str(exc), status="failed")
        raise self.retry(exc=exc)


# ─── Task: AI pipeline ────────────────────────────────────────────────────────

@celery.task(bind=True, max_retries=2, default_retry_delay=60)
def run_ai_pipeline_task(self, document_id: str, job_id: str, text: str):
    """
    Run local AI pipeline: summarize + classify + extract entities.
    Input text comes from OCR or native PDF extraction.
    """
    _update_job(job_id, "running", progress=5)
    try:
        from ai.local_ai import run_full_ai_pipeline
        from models import DocStatus

        result = run_full_ai_pipeline(text)
        _update_job(job_id, "running", progress=90)

        _update_doc(document_id,
                    ai_summary=result.get("ai_summary"),
                    classification=result.get("classification", "unknown"),
                    class_confidence=result.get("class_confidence"),
                    extracted_entities=result.get("extracted_entities"),
                    ai_keywords=result.get("ai_keywords"))

        _update_job(job_id, "success", progress=100,
                    result={"summary_len": len(result.get("ai_summary", "")),
                            "classification": result.get("classification")})
        logger.info("AI pipeline completed for %s", document_id)
        return {"status": "ok", "document_id": document_id}

    except Exception as exc:
        logger.error("AI pipeline failed for %s: %s", document_id, exc)
        _update_job(job_id, "failed", error=str(exc))
        raise self.retry(exc=exc)


# ─── Task: Embeddings ────────────────────────────────────────────────────────

@celery.task(bind=True, max_retries=2, default_retry_delay=30)
def run_embed_task(self, document_id: str, job_id: str, text: str):
    """Generate and store embeddings for semantic search."""
    _update_job(job_id, "running", progress=5)
    try:
        from embeddings.embed_service import index_document
        from models import DocumentChunk, Embedding, db
        from extensions import get_db_session

        n_chunks = index_document(document_id, text,
                                   extra_meta={"document_id": document_id})

        _update_job(job_id, "success", progress=100,
                    result={"chunks_indexed": n_chunks})
        logger.info("Embeddings indexed for %s: %d chunks", document_id, n_chunks)
        return {"status": "ok", "chunks": n_chunks}

    except Exception as exc:
        logger.error("Embed task failed for %s: %s", document_id, exc)
        _update_job(job_id, "failed", error=str(exc))
        raise self.retry(exc=exc)


# ─── Task: Thumbnail ──────────────────────────────────────────────────────────

@celery.task(bind=True, max_retries=2)
def run_thumbnail_task(self, document_id: str, job_id: str, storage_key: str):
    """Rasterise page 1 → thumbnail, save to storage."""
    _update_job(job_id, "running", progress=10)
    try:
        from storage.storage_service import get_storage
        import io
        from PIL import Image

        pdf_bytes = get_storage().download(storage_key)

        try:
            import fitz
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            pix = doc.load_page(0).get_pixmap(matrix=fitz.Matrix(0.5, 0.5))
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        except ImportError:
            from pdf2image import convert_from_bytes
            pages = convert_from_bytes(pdf_bytes, dpi=72, first_page=1, last_page=1)
            img = pages[0]

        img.thumbnail((280, 380))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=75)
        thumb_key = f"thumbnails/{document_id}.jpg"
        get_storage().upload(thumb_key, buf.getvalue(), "image/jpeg")

        _update_doc(document_id, thumbnail_key=thumb_key)
        _update_job(job_id, "success", progress=100,
                    result={"thumbnail_key": thumb_key})
        return {"status": "ok", "key": thumb_key}

    except Exception as exc:
        logger.error("Thumbnail task failed for %s: %s", document_id, exc)
        _update_job(job_id, "failed", error=str(exc))
        raise


# ─── Task: Cleanup ────────────────────────────────────────────────────────────

@celery.task
def run_cleanup_task():
    """
    Nightly cleanup:
      - delete documents expired by retention policy
      - purge temp files older than 24h
    """
    import os
    import glob
    from datetime import timedelta
    from models import Document, DocStatus
    from extensions import get_db_session

    now    = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=24)

    # Clean temp files
    for pattern in ["temp/uploads/*", "temp/output/*"]:
        for f in glob.glob(pattern):
            try:
                mtime = datetime.fromtimestamp(os.path.getmtime(f), tz=timezone.utc)
                if mtime < cutoff:
                    os.remove(f)
                    logger.debug("Cleaned temp file: %s", f)
            except Exception:
                pass

    # Expire documents past their expires_at
    try:
        with get_db_session() as session:
            expired = session.query(Document).filter(
                Document.expires_at < now,
                Document.gdpr_deleted_at.is_(None),
            ).all()
            for doc in expired:
                doc.gdpr_deleted_at = now
                doc.ocr_text        = None
                doc.ai_summary      = None
                logger.info("GDPR-expired document %s", doc.id)
            session.commit()
    except Exception as e:
        logger.error("Cleanup DB step failed: %s", e)

    return {"cleaned_at": now.isoformat()}
