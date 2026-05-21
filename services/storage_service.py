"""
services/storage_service.py  —  PDFforge v4 Storage Architecture
=================================================================

Scalable cloud-style document storage with:
  - Output file tracking (for downloads + analytics)
  - Source upload retention (for AI training pipeline, opt-in)
  - Metadata indexing with JSON store (swap to PostgreSQL table in prod)
  - Configurable retention policies with background cleanup
  - Local disk / AWS S3 / Cloudflare R2 / MinIO backends

Frontend messaging rules:
  NEVER expose: "local storage", "disk", "saved locally", temp paths
  ALWAYS use:   "Securely Processed", "Ready to Download", "Files removed after session"
"""

import os
import uuid
import json
import time
import shutil
import threading
import hashlib
from datetime import datetime, timezone, timedelta
from pathlib import Path

# ─── Configuration ────────────────────────────────────────────────────────────

STORAGE_BACKEND        = os.environ.get("STORAGE_BACKEND",           "local")
LOCAL_STORAGE_DIR      = os.environ.get("LOCAL_STORAGE_DIR",         "storage/files")
LOCAL_META_DIR         = os.environ.get("LOCAL_META_DIR",            "storage/meta")
PUBLIC_BASE_URL        = os.environ.get("PUBLIC_BASE_URL",           "http://localhost:4000")
DOWNLOAD_URL_EXPIRY    = int(os.environ.get("DOWNLOAD_URL_EXPIRY_HOURS", 4)) * 3600
OUTPUT_RETENTION_HOURS = int(os.environ.get("OUTPUT_RETENTION_HOURS", 2))
UPLOAD_RETENTION_HOURS = int(os.environ.get("UPLOAD_RETENTION_HOURS", 1))

# Set to "1" to retain source uploads for AI training pipeline
RETAIN_UPLOADS_FOR_AI  = os.environ.get("RETAIN_UPLOADS_FOR_AI", "0") == "1"


# ─── Metadata Store ──────────────────────────────────────────────────────────

class MetadataStore:
    """
    Thread-safe JSON metadata index.
    Each record schema:
      id, key, filename, url, size_bytes, tool_used, file_type,
      created_at, expires_at, deleted, checksum, storage
    """

    def __init__(self, meta_dir: str):
        self._dir        = Path(meta_dir)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._lock       = threading.Lock()
        self._idx_path   = self._dir / "index.json"
        self._index      = self._load()

    def _load(self):
        if self._idx_path.exists():
            try:
                return json.loads(self._idx_path.read_text())
            except Exception:
                pass
        return {}

    def _flush(self):
        tmp = self._idx_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._index, indent=2))
        tmp.replace(self._idx_path)

    def put(self, record: dict):
        with self._lock:
            self._index[record["id"]] = record
            self._flush()

    def get(self, fid: str):
        return self._index.get(fid)

    def mark_deleted(self, fid: str):
        with self._lock:
            if fid in self._index:
                self._index[fid]["deleted"] = True
                self._flush()

    def expired_records(self):
        now = datetime.now(timezone.utc)
        out = []
        for rec in self._index.values():
            if rec.get("deleted") or not rec.get("expires_at"):
                continue
            try:
                if now >= datetime.fromisoformat(rec["expires_at"]):
                    out.append(rec)
            except Exception:
                pass
        return out

    def stats(self):
        recs    = list(self._index.values())
        active  = [r for r in recs if not r.get("deleted")]
        return {
            "total_records":  len(recs),
            "active_outputs": sum(1 for r in active if r.get("file_type") == "output"),
            "active_uploads": sum(1 for r in active if r.get("file_type") == "upload"),
            "deleted":        len(recs) - len(active),
            "active_bytes":   sum(r.get("size_bytes", 0) for r in active),
        }


_meta_store = None

def get_meta_store() -> MetadataStore:
    global _meta_store
    if _meta_store is None:
        _meta_store = MetadataStore(LOCAL_META_DIR)
    return _meta_store


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _new_id():          return uuid.uuid4().hex
def _uid10():           return uuid.uuid4().hex[:10]

def _storage_key(filename: str, file_type: str = "output") -> str:
    date = datetime.now(timezone.utc).strftime("%Y/%m/%d")
    return f"{file_type}/{date}/{_uid10()}_{Path(filename).name}"

def _expiry_iso(hours: int):
    if hours <= 0: return None
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()

def _checksum(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read(1_048_576))
    return h.hexdigest()[:16]


# ─── Local Storage Backend ────────────────────────────────────────────────────

class LocalStorage:
    """
    File system storage. Directory structure:
      storage/files/
        output/YYYY/MM/DD/<uid>_<filename>    ← processed outputs
        upload/YYYY/MM/DD/<uid>_<filename>    ← source uploads (opt-in)
    """

    def __init__(self):
        self.base = Path(LOCAL_STORAGE_DIR)
        self.base.mkdir(parents=True, exist_ok=True)

    def save(self, src: str, filename: str,
             file_type="output", tool_used="",
             retention_hours=OUTPUT_RETENTION_HOURS) -> dict:
        key  = _storage_key(filename, file_type)
        dest = self.base / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)

        fid    = _new_id()
        record = {
            "id":         fid,
            "key":        key,
            "filename":   Path(filename).name,
            "url":        f"{PUBLIC_BASE_URL}/files/{key}",
            "size_bytes": dest.stat().st_size,
            "tool_used":  tool_used,
            "file_type":  file_type,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "expires_at": _expiry_iso(retention_hours),
            "deleted":    False,
            "checksum":   _checksum(src),
            "storage":    "local",
        }
        get_meta_store().put(record)
        _schedule_expiry(record)
        return record

    def delete(self, key: str):
        p = self.base / key
        try:
            if p.exists(): p.unlink()
        except Exception as e:
            print(f"[storage] delete error {key}: {e}")

    def get_path(self, key: str) -> str:
        return str(self.base / key)

    def exists(self, key: str) -> bool:
        return (self.base / key).exists()


# ─── S3 / R2 / MinIO Backend ─────────────────────────────────────────────────

class S3Storage:
    """
    S3-compatible object storage.

    Cloudflare R2 env vars:
      S3_ENDPOINT_URL, S3_ACCESS_KEY, S3_SECRET_KEY, S3_BUCKET, S3_REGION=auto

    AWS S3 env vars:
      S3_ACCESS_KEY, S3_SECRET_KEY, S3_BUCKET, S3_REGION=us-east-1
      (omit S3_ENDPOINT_URL for AWS)
    """

    _CT = {
        ".pdf":  "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".zip":  "application/zip",
        ".png":  "image/png",
        ".jpg":  "image/jpeg",
        ".webp": "image/webp",
    }

    def __init__(self):
        import boto3
        from botocore.config import Config
        self.bucket = os.environ["S3_BUCKET"]
        self.region = os.environ.get("S3_REGION", "auto")
        ep          = os.environ.get("S3_ENDPOINT_URL")
        self.client = boto3.session.Session().client(
            "s3",
            region_name           = self.region,
            endpoint_url          = ep,
            aws_access_key_id     = os.environ["S3_ACCESS_KEY"],
            aws_secret_access_key = os.environ["S3_SECRET_KEY"],
            config                = Config(signature_version="s3v4"),
        )

    def save(self, src: str, filename: str,
             file_type="output", tool_used="",
             retention_hours=OUTPUT_RETENTION_HOURS) -> dict:
        key  = _storage_key(filename, file_type)
        size = Path(src).stat().st_size
        ct   = self._CT.get(Path(filename).suffix.lower(), "application/octet-stream")

        with open(src, "rb") as f:
            self.client.put_object(
                Bucket=self.bucket, Key=key, Body=f, ContentType=ct,
                Metadata={"tool": tool_used, "file-type": file_type,
                          "created-at": datetime.now(timezone.utc).isoformat()},
            )

        url  = self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=DOWNLOAD_URL_EXPIRY,
        )
        fid    = _new_id()
        record = {
            "id":         fid,
            "key":        key,
            "filename":   Path(filename).name,
            "url":        url,
            "size_bytes": size,
            "tool_used":  tool_used,
            "file_type":  file_type,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "expires_at": _expiry_iso(retention_hours),
            "deleted":    False,
            "checksum":   _checksum(src),
            "storage":    "s3",
            "bucket":     self.bucket,
        }
        get_meta_store().put(record)
        _schedule_expiry(record)
        return record

    def delete(self, key: str):
        try: self.client.delete_object(Bucket=self.bucket, Key=key)
        except Exception as e: print(f"[storage] S3 delete error: {e}")

    def exists(self, key: str) -> bool:
        try: self.client.head_object(Bucket=self.bucket, Key=key); return True
        except Exception: return False

    def refresh_url(self, key: str) -> str:
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=DOWNLOAD_URL_EXPIRY,
        )


# ─── Factory ─────────────────────────────────────────────────────────────────

_storage = None

def get_storage():
    global _storage
    if _storage is None:
        b = STORAGE_BACKEND.lower()
        if b in ("s3", "r2", "minio"):
            _storage = S3Storage()
            print(f"[storage] S3-compatible — bucket: {os.environ.get('S3_BUCKET','?')}")
        else:
            _storage = LocalStorage()
            print(f"[storage] Local — dir: {LOCAL_STORAGE_DIR}")
    return _storage


# ─── Retention / Expiry ──────────────────────────────────────────────────────

def _schedule_expiry(record: dict):
    """Schedule background deletion when retention expires."""
    exp = record.get("expires_at")
    if not exp: return
    try:
        delay = max(0, (datetime.fromisoformat(exp) - datetime.now(timezone.utc)).total_seconds()) + 10
    except Exception:
        return

    def _delete():
        time.sleep(delay)
        try:
            get_storage().delete(record["key"])
            get_meta_store().mark_deleted(record["id"])
        except Exception as e:
            print(f"[storage] expiry cleanup error: {e}")

    threading.Thread(target=_delete, daemon=True).start()


def run_retention_sweep():
    """
    Sweep for records whose expiry passed during downtime.
    Call at app startup.
    """
    def _sweep():
        time.sleep(20)
        for rec in get_meta_store().expired_records():
            try:
                get_storage().delete(rec["key"])
                get_meta_store().mark_deleted(rec["id"])
                print(f"[storage] sweep deleted: {rec['key']}")
            except Exception as e:
                print(f"[storage] sweep error: {e}")

    threading.Thread(target=_sweep, daemon=True).start()


# ─── Public API ──────────────────────────────────────────────────────────────

def save_file(source_path: str, filename: str,
              tool_used: str = "",
              retention_hours: int = OUTPUT_RETENTION_HOURS) -> dict:
    """
    Save a processed output file. Returns record safe for API responses.
    Never expose 'storage', 'key', 'checksum' fields to frontend users.
    """
    return get_storage().save(
        source_path, filename,
        file_type="output", tool_used=tool_used,
        retention_hours=retention_hours,
    )


def save_upload(source_path: str, filename: str, tool_used: str = ""):
    """
    Optionally retain source upload for AI training pipeline.
    Returns record or None if RETAIN_UPLOADS_FOR_AI=0.
    """
    if not RETAIN_UPLOADS_FOR_AI: return None
    return get_storage().save(
        source_path, filename,
        file_type="upload", tool_used=tool_used,
        retention_hours=UPLOAD_RETENTION_HOURS,
    )


def delete_file(key: str):
    get_storage().delete(key)


def file_exists(key: str) -> bool:
    return get_storage().exists(key)


def refresh_download_url(key: str) -> str:
    s = get_storage()
    if isinstance(s, S3Storage):
        return s.refresh_url(key)
    return f"{PUBLIC_BASE_URL}/files/{key}"


def storage_stats() -> dict:
    meta    = get_meta_store().stats()
    disk_b  = 0
    if STORAGE_BACKEND.lower() not in ("s3", "r2", "minio"):
        try:
            disk_b = sum(f.stat().st_size for f in Path(LOCAL_STORAGE_DIR).rglob("*") if f.is_file())
        except Exception:
            pass
    return {**meta, "backend": STORAGE_BACKEND, "disk_bytes": disk_b,
            "retention": {"output_hours": OUTPUT_RETENTION_HOURS,
                          "upload_hours": UPLOAD_RETENTION_HOURS,
                          "retain_uploads": RETAIN_UPLOADS_FOR_AI}}


# ── Aliases for backward compatibility ────────────────────────────────────────

def store_output(source_path: str, tool_used: str = "") -> dict:
    """
    Alias of save_file() — kept for any legacy code that imports store_output.
    Returns the same record dict with 'url', 'filename', 'size_bytes', etc.
    """
    import os
    filename = os.path.basename(source_path)
    return save_file(source_path, filename, tool_used=tool_used)
