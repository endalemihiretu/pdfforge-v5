"""
models/__init__.py
SQLAlchemy ORM models for PDFforge persistent storage.
All models are additive — existing routes/services are unaffected.
"""
import uuid
import enum
from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def _uuid():
    return str(uuid.uuid4())


def _now():
    return datetime.now(timezone.utc)


# ─── Enums ────────────────────────────────────────────────────────────────────

class DocStatus(str, enum.Enum):
    PENDING    = "pending"
    PROCESSING = "processing"
    READY      = "ready"
    FAILED     = "failed"

class DocClass(str, enum.Enum):
    INVOICE  = "invoice"
    CONTRACT = "contract"
    RESUME   = "resume"
    LEGAL    = "legal"
    BANK     = "bank_statement"
    REPORT   = "report"
    MEDICAL  = "medical"
    GENERAL  = "general"
    UNKNOWN  = "unknown"

class JobType(str, enum.Enum):
    OCR        = "ocr"
    EMBED      = "embed"
    SUMMARIZE  = "summarize"
    CLASSIFY   = "classify"
    EXTRACT    = "extract"
    THUMBNAIL  = "thumbnail"
    CHUNK      = "chunk"
    CLEANUP    = "cleanup"

class JobStatus(str, enum.Enum):
    QUEUED   = "queued"
    RUNNING  = "running"
    SUCCESS  = "success"
    FAILED   = "failed"
    RETRYING = "retrying"


# ─── AnonymousUser ─────────────────────────────────────────────────────────────

class AnonymousUser(db.Model):
    __tablename__ = "anonymous_users"

    id           = db.Column(db.String(36), primary_key=True, default=_uuid)
    fingerprint  = db.Column(db.String(128), index=True)
    ip_address   = db.Column(db.String(64))
    user_agent   = db.Column(db.Text)
    country      = db.Column(db.String(4))
    first_seen   = db.Column(db.DateTime(timezone=True), default=_now)
    last_seen    = db.Column(db.DateTime(timezone=True), default=_now, onupdate=_now)

    # Future: will be set when user registers an account
    upgraded_user_id = db.Column(db.String(36), nullable=True)

    documents = db.relationship("Document", back_populates="anon_user", lazy="dynamic")

    def to_dict(self):
        return {"id": self.id, "first_seen": self.first_seen.isoformat(),
                "last_seen": self.last_seen.isoformat()}


# ─── Document ──────────────────────────────────────────────────────────────────

class Document(db.Model):
    __tablename__ = "documents"
    __table_args__ = (
        db.Index("ix_doc_session_created", "session_id", "created_at"),
        db.Index("ix_doc_status",          "status"),
    )

    id                 = db.Column(db.String(36), primary_key=True, default=_uuid)
    session_id         = db.Column(db.String(36), nullable=False, index=True)
    anon_user_id       = db.Column(db.String(36), db.ForeignKey("anonymous_users.id"), nullable=True)

    # File metadata
    original_filename  = db.Column(db.String(512), nullable=False)
    safe_filename      = db.Column(db.String(512), nullable=False)
    mime_type          = db.Column(db.String(64),  nullable=False, default="application/pdf")
    file_size_bytes    = db.Column(db.Integer,     nullable=False)
    page_count         = db.Column(db.Integer)
    sha256             = db.Column(db.String(64),  index=True)

    # Storage
    storage_key        = db.Column(db.String(1024))
    storage_bucket     = db.Column(db.String(128))
    thumbnail_key      = db.Column(db.String(1024))

    # Processing state
    status             = db.Column(db.Enum(DocStatus), default=DocStatus.PENDING, nullable=False)
    processing_error   = db.Column(db.Text)

    # Content
    ocr_text           = db.Column(db.Text)
    ocr_language       = db.Column(db.String(16))
    detected_language  = db.Column(db.String(16))
    word_count         = db.Column(db.Integer)

    # AI outputs
    ai_summary         = db.Column(db.Text)
    classification     = db.Column(db.Enum(DocClass), default=DocClass.UNKNOWN)
    class_confidence   = db.Column(db.Float)
    extracted_entities = db.Column(db.JSON)
    ai_keywords        = db.Column(db.JSON)

    # Privacy
    retain_training    = db.Column(db.Boolean, default=True)
    gdpr_deleted_at    = db.Column(db.DateTime(timezone=True))

    # Timestamps
    created_at         = db.Column(db.DateTime(timezone=True), default=_now, nullable=False)
    updated_at         = db.Column(db.DateTime(timezone=True), default=_now, onupdate=_now)
    expires_at         = db.Column(db.DateTime(timezone=True))

    # Relationships
    anon_user  = db.relationship("AnonymousUser", back_populates="documents")
    chunks     = db.relationship("DocumentChunk", back_populates="document",
                                 cascade="all, delete-orphan", lazy="dynamic")
    jobs       = db.relationship("ProcessingJob",  back_populates="document",
                                 cascade="all, delete-orphan", lazy="dynamic")
    embeddings = db.relationship("Embedding",      back_populates="document",
                                 cascade="all, delete-orphan", lazy="dynamic")
    audit_logs = db.relationship("AuditLog",       back_populates="document",
                                 cascade="all, delete-orphan", lazy="dynamic")

    def to_dict(self, full=False):
        d = {
            "id":               self.id,
            "original_filename": self.original_filename,
            "file_size_bytes":  self.file_size_bytes,
            "page_count":       self.page_count,
            "status":           self.status.value if self.status else None,
            "classification":   self.classification.value if self.classification else None,
            "class_confidence": self.class_confidence,
            "detected_language": self.detected_language,
            "word_count":       self.word_count,
            "ai_summary":       self.ai_summary,
            "ai_keywords":      self.ai_keywords,
            "created_at":       self.created_at.isoformat() if self.created_at else None,
        }
        if full:
            d["ocr_text"]          = self.ocr_text
            d["extracted_entities"] = self.extracted_entities
            d["storage_key"]       = self.storage_key
        return d


# ─── DocumentChunk ─────────────────────────────────────────────────────────────

class DocumentChunk(db.Model):
    __tablename__ = "document_chunks"

    id           = db.Column(db.String(36), primary_key=True, default=_uuid)
    document_id  = db.Column(db.String(36), db.ForeignKey("documents.id", ondelete="CASCADE"),
                             nullable=False, index=True)
    chunk_index  = db.Column(db.Integer, nullable=False)
    page_number  = db.Column(db.Integer)
    text         = db.Column(db.Text, nullable=False)
    token_count  = db.Column(db.Integer)
    char_count   = db.Column(db.Integer)
    vector_id    = db.Column(db.String(256), index=True)  # ID in FAISS / Qdrant
    created_at   = db.Column(db.DateTime(timezone=True), default=_now)

    document  = db.relationship("Document", back_populates="chunks")
    embedding = db.relationship("Embedding", back_populates="chunk",
                                uselist=False, cascade="all, delete-orphan")

    def to_dict(self):
        return {"id": self.id, "chunk_index": self.chunk_index,
                "page_number": self.page_number, "text": self.text,
                "token_count": self.token_count}


# ─── Embedding ─────────────────────────────────────────────────────────────────

class Embedding(db.Model):
    __tablename__ = "embeddings"

    id            = db.Column(db.String(36), primary_key=True, default=_uuid)
    document_id   = db.Column(db.String(36), db.ForeignKey("documents.id", ondelete="CASCADE"),
                              nullable=False, index=True)
    chunk_id      = db.Column(db.String(36), db.ForeignKey("document_chunks.id", ondelete="CASCADE"),
                              nullable=True, index=True)
    model         = db.Column(db.String(64), nullable=False)
    dimensions    = db.Column(db.Integer, nullable=False)
    vector_bytes  = db.Column(db.LargeBinary)   # raw float32 numpy array bytes
    faiss_index   = db.Column(db.Integer, index=True)  # position in FAISS index
    created_at    = db.Column(db.DateTime(timezone=True), default=_now)

    document = db.relationship("Document", back_populates="embeddings")
    chunk    = db.relationship("DocumentChunk", back_populates="embedding")


# ─── ProcessingJob ─────────────────────────────────────────────────────────────

class ProcessingJob(db.Model):
    __tablename__ = "processing_jobs"

    id             = db.Column(db.String(36), primary_key=True, default=_uuid)
    document_id    = db.Column(db.String(36), db.ForeignKey("documents.id", ondelete="CASCADE"),
                               nullable=False, index=True)
    celery_task_id = db.Column(db.String(128), index=True)
    job_type       = db.Column(db.Enum(JobType),   nullable=False)
    status         = db.Column(db.Enum(JobStatus), default=JobStatus.QUEUED, nullable=False, index=True)
    progress       = db.Column(db.Integer, default=0)
    error_msg      = db.Column(db.Text)
    result         = db.Column(db.JSON)
    retry_count    = db.Column(db.Integer, default=0)
    queued_at      = db.Column(db.DateTime(timezone=True), default=_now)
    started_at     = db.Column(db.DateTime(timezone=True))
    finished_at    = db.Column(db.DateTime(timezone=True))

    document = db.relationship("Document", back_populates="jobs")

    def to_dict(self):
        return {
            "id": self.id, "job_type": self.job_type.value,
            "status": self.status.value, "progress": self.progress,
            "error_msg": self.error_msg,
            "queued_at": self.queued_at.isoformat() if self.queued_at else None,
        }


# ─── AuditLog ──────────────────────────────────────────────────────────────────

class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id          = db.Column(db.String(36), primary_key=True, default=_uuid)
    document_id = db.Column(db.String(36), db.ForeignKey("documents.id", ondelete="SET NULL"),
                            nullable=True, index=True)
    session_id  = db.Column(db.String(36), index=True)
    action      = db.Column(db.String(64), nullable=False, index=True)
    ip_address  = db.Column(db.String(64))
    user_agent  = db.Column(db.Text)
    extra       = db.Column(db.JSON)
    created_at  = db.Column(db.DateTime(timezone=True), default=_now, nullable=False, index=True)

    document = db.relationship("Document", back_populates="audit_logs")


# ─── APIKey ────────────────────────────────────────────────────────────────────

class APIKey(db.Model):
    """Foundation for future API platform — not exposed in current UI."""
    __tablename__ = "api_keys"

    id           = db.Column(db.String(36), primary_key=True, default=_uuid)
    name         = db.Column(db.String(128), nullable=False)
    key_prefix   = db.Column(db.String(12),  nullable=False)
    key_hash     = db.Column(db.String(64),  nullable=False, index=True, unique=True)
    owner_id     = db.Column(db.String(36))       # future user FK
    scopes       = db.Column(db.JSON)
    rate_limit   = db.Column(db.Integer, default=60)
    is_active    = db.Column(db.Boolean, default=True)
    total_calls  = db.Column(db.Integer, default=0)
    last_used_at = db.Column(db.DateTime(timezone=True))
    created_at   = db.Column(db.DateTime(timezone=True), default=_now)
    expires_at   = db.Column(db.DateTime(timezone=True))

    @staticmethod
    def generate():
        import secrets, hashlib
        raw = "pfk_" + secrets.token_urlsafe(32)
        h   = hashlib.sha256(raw.encode()).hexdigest()
        return raw, h


# ─── AnalyticsEvent ──────────────────────────────────────────────────────────
# Added in PDFforge v4 upgrade for production usage tracking.

class AnalyticsEvent(db.Model):
    __tablename__ = "analytics_events"

    id                 = db.Column(db.Integer, primary_key=True, autoincrement=True)
    event_type         = db.Column(db.String(64), index=True)
    ip_hash            = db.Column(db.String(32))          # hashed, not raw IP
    file_size          = db.Column(db.BigInteger, nullable=True)
    processing_time_ms = db.Column(db.Float, nullable=True)
    tool_used          = db.Column(db.String(64), nullable=True, index=True)
    success            = db.Column(db.Boolean, default=True)
    created_at         = db.Column(db.DateTime, default=_now, index=True)

    def to_dict(self):
        return {
            "id": self.id,
            "tool": self.tool_used,
            "success": self.success,
            "processing_ms": self.processing_time_ms,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
