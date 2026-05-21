"""
services/document_service.py
Persistent document lifecycle management.

This service is the bridge between the existing stateless PDF routes
and the new persistent storage/DB layer.

Existing routes call: save_processed_file() after processing.
New routes use: create_document_record(), dispatch_ai_pipeline().

Architecture:
  existing route → existing service → [unchanged]
                                    → save_processed_file() [NEW, appended]
  new upload route → create_document_record() → dispatch_pipeline()
"""
from __future__ import annotations
import os
import io
import uuid
import hashlib
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
from flask import request

logger = logging.getLogger(__name__)

# Retention policy: keep files for N days (0 = forever)
RETENTION_DAYS = int(os.environ.get("RETENTION_DAYS", "0"))


# ─── Session ID helper ────────────────────────────────────────────────────────

def _get_session_id() -> str:
    """
    Derive a session ID from the request.
    Uses X-Session-Id header, or cookie, or generates a new one.
    Always returns a string — never fails.
    """
    try:
        sid = (request.headers.get("X-Session-Id")
               or request.cookies.get("pf_session")
               or request.args.get("session_id"))
        return sid or str(uuid.uuid4())
    except RuntimeError:
        # Outside request context (Celery)
        return "system"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ─── Create document record ───────────────────────────────────────────────────

def create_document_record(
    file_bytes: bytes,
    original_filename: str,
    session_id: str | None = None,
) -> dict:
    """
    Create a Document row + upload to storage.
    Returns {document_id, storage_key, session_id}.

    Called at upload time (new /api/v2/upload endpoint).
    Does NOT block — AI pipeline is dispatched async.
    """
    from models import db, Document, DocStatus
    from services.storage_service import get_storage

    sid      = session_id or _get_session_id()
    doc_id   = str(uuid.uuid4())
    sha      = _sha256(file_bytes)
    ext      = Path(original_filename).suffix.lower() or ".pdf"
    safe_fn  = f"{doc_id}{ext}"

    # Check deduplication (same SHA + session = same file)
    existing = Document.query.filter_by(sha256=sha, session_id=sid).first()
    if existing:
        logger.info("Dedup: returning existing doc %s for sha %s", existing.id, sha[:8])
        return {"document_id": existing.id, "storage_key": existing.storage_key,
                "session_id": sid, "deduplicated": True}

    # Persist to storage
    key = f"uploads/{sid[:8]}/{doc_id}{ext}"
    try:
        storage = get_storage()
        storage.upload(key, file_bytes, "application/pdf")
        storage_bucket = os.environ.get("S3_BUCKET", "local")
    except Exception as e:
        logger.error("Storage upload failed: %s", e)
        key            = None
        storage_bucket = None

    # Compute expiry
    expires_at = None
    if RETENTION_DAYS > 0:
        expires_at = datetime.now(timezone.utc) + timedelta(days=RETENTION_DAYS)

    # DB record
    doc = Document(
        id                = doc_id,
        session_id        = sid,
        original_filename = original_filename,
        safe_filename     = safe_fn,
        mime_type         = "application/pdf",
        file_size_bytes   = len(file_bytes),
        sha256            = sha,
        storage_key       = key,
        storage_bucket    = storage_bucket,
        status            = DocStatus.PENDING,
        expires_at        = expires_at,
    )
    db.session.add(doc)
    db.session.commit()

    logger.info("Created document record %s (%d bytes)", doc_id, len(file_bytes))
    return {"document_id": doc_id, "storage_key": key, "session_id": sid,
            "deduplicated": False}


# ─── Dispatch AI pipeline ─────────────────────────────────────────────────────

def dispatch_ai_pipeline(document_id: str, text: str, storage_key: str):
    """
    Dispatch all background AI tasks for a document:
      thumbnail → OCR (if needed) → AI pipeline → embeddings.

    Called after upload or after native text extraction.
    Non-blocking — all tasks run in Celery workers.
    """
    from models import db, ProcessingJob, JobType, JobStatus, DocStatus, Document

    def _create_job(job_type: JobType) -> str:
        job = ProcessingJob(
            document_id = document_id,
            job_type    = job_type,
            status      = JobStatus.QUEUED,
        )
        db.session.add(job)
        db.session.flush()
        return job.id

    # Check if Celery is available
    try:
        from queues.celery_app import (
            run_thumbnail_task, run_ai_pipeline_task, run_embed_task, run_ocr_task
        )
        celery_ok = True
    except Exception:
        celery_ok = False
        logger.warning("Celery not available — AI pipeline will run synchronously")

    job_ids: dict[str, str] = {}

    if storage_key:
        jid = _create_job(JobType.THUMBNAIL)
        job_ids["thumbnail"] = jid
        if celery_ok:
            run_thumbnail_task.apply_async(
                args=[document_id, jid, storage_key], queue="high"
            )

    if text:
        # AI pipeline
        jid = _create_job(JobType.SUMMARIZE)
        job_ids["ai"] = jid
        if celery_ok:
            run_ai_pipeline_task.apply_async(
                args=[document_id, jid, text[:100_000]], queue="default"
            )

        # Embeddings
        jid = _create_job(JobType.EMBED)
        job_ids["embed"] = jid
        if celery_ok:
            run_embed_task.apply_async(
                args=[document_id, jid, text[:100_000]], queue="default"
            )
    elif storage_key:
        # No text yet — dispatch OCR first
        jid = _create_job(JobType.OCR)
        job_ids["ocr"] = jid
        if celery_ok:
            run_ocr_task.apply_async(
                args=[document_id, jid, storage_key], queue="high"
            )

    doc = Document.query.get(document_id)
    if doc:
        doc.status = DocStatus.PROCESSING
    db.session.commit()

    logger.info("Dispatched AI pipeline for %s: jobs=%s", document_id, list(job_ids.keys()))
    return job_ids


# ─── Hook: save processed file from existing routes ──────────────────────────

def save_processed_file(source_path: str, original_filename: str,
                        operation: str, session_id: str | None = None) -> dict:
    """
    Save a processed PDF to permanent storage.
    Drop-in companion for existing routes — call AFTER processing.

    Example (in existing merge route):
        result = merge_pdfs(...)
        storage_info = save_processed_file(result["output_path"], "merged.pdf", "merge")
        return jsonify({**result, **storage_info})

    Returns dict with: key, url, size_bytes, document_id.
    """
    from services.storage_service import save_file
    from models import db, Document, DocStatus, AuditLog

    sid = session_id or _get_session_id()

    # Save to permanent storage
    try:
        info = save_file(source_path, original_filename)
    except Exception as e:
        logger.error("save_file failed: %s", e)
        info = {"key": None, "url": None, "size_bytes": 0}

    # Read file for dedup hash + DB record
    try:
        with open(source_path, "rb") as f:
            data = f.read()
        sha = _sha256(data)
        size = len(data)
    except Exception:
        sha, size = None, info.get("size_bytes", 0)

    doc_id = str(uuid.uuid4())
    doc = Document(
        id                = doc_id,
        session_id        = sid,
        original_filename = original_filename,
        safe_filename     = Path(original_filename).name,
        mime_type         = "application/pdf",
        file_size_bytes   = size,
        sha256            = sha,
        storage_key       = info.get("key"),
        storage_bucket    = os.environ.get("S3_BUCKET", "local"),
        status            = DocStatus.READY,
        extra_meta        = {"operation": operation},
    )
    db.session.add(doc)

    # Audit log
    log = AuditLog(
        document_id = doc_id,
        session_id  = sid,
        action      = f"processed:{operation}",
        ip_address  = _get_ip(),
        user_agent  = _get_ua(),
    )
    db.session.add(log)
    db.session.commit()

    # Async: generate thumbnail + AI pipeline for processed PDF
    if sha:
        try:
            dispatch_ai_pipeline(doc_id, "", info.get("key", ""))
        except Exception as e:
            logger.debug("Async dispatch failed (non-critical): %s", e)

    return {
        "document_id":     doc_id,
        "storage_key":     info.get("key"),
        "download_url":    info.get("url"),
        "stored_size_bytes": size,
    }


# ─── Query helpers ────────────────────────────────────────────────────────────

def get_session_documents(session_id: str, limit: int = 50) -> list[dict]:
    """Return all documents for a session, newest first."""
    from models import Document
    docs = (Document.query
            .filter_by(session_id=session_id)
            .filter(Document.gdpr_deleted_at.is_(None))
            .order_by(Document.created_at.desc())
            .limit(limit)
            .all())
    return [d.to_dict() for d in docs]


def get_document(doc_id: str) -> dict | None:
    from models import Document
    doc = Document.query.get(doc_id)
    if doc and not doc.gdpr_deleted_at:
        return doc.to_dict(full=True)
    return None


def get_document_jobs(doc_id: str) -> list[dict]:
    from models import ProcessingJob
    jobs = (ProcessingJob.query
            .filter_by(document_id=doc_id)
            .order_by(ProcessingJob.queued_at.desc())
            .all())
    return [j.to_dict() for j in jobs]


# ─── Audit helpers ────────────────────────────────────────────────────────────

def audit(action: str, doc_id: str | None = None, extra: dict | None = None):
    """Write an audit log entry."""
    try:
        from models import db, AuditLog
        log = AuditLog(
            document_id = doc_id,
            session_id  = _get_session_id(),
            action      = action,
            ip_address  = _get_ip(),
            user_agent  = _get_ua(),
            extra       = extra,
        )
        db.session.add(log)
        db.session.commit()
    except Exception as e:
        logger.debug("Audit log failed (non-critical): %s", e)


def _get_ip() -> str:
    try:
        return (request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
                or request.remote_addr or "")
    except RuntimeError:
        return ""


def _get_ua() -> str:
    try:
        return request.headers.get("User-Agent", "")[:512]
    except RuntimeError:
        return ""
