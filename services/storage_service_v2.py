"""
services/storage_service_v2.py
Extended storage service that wraps the existing storage_service.py
and adds the download() and upload() methods needed by new components.

IMPORTANT: The existing storage_service.py is NOT modified.
This module re-exports everything from it and adds new capabilities.
"""
from __future__ import annotations
import os
import io
import logging
from pathlib import Path

# Re-export everything from original storage service (preserves backward compat)
from services.storage_service import (
    get_storage as _get_storage_base,
    save_file,
    delete_file,
    file_exists,
    refresh_download_url,
    LocalStorage,
    S3Storage,
)

logger = logging.getLogger(__name__)


class ExtendedLocalStorage(LocalStorage):
    """Extends LocalStorage with upload() and download() methods."""

    def upload(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        """Upload bytes at a specific key."""
        dest = self.base / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return key

    def download(self, key: str) -> bytes:
        """Download bytes by key."""
        path = self.base / key
        if not path.exists():
            raise FileNotFoundError(f"Key not found: {key}")
        return path.read_bytes()

    def signed_url(self, key: str, expires: int = 3600) -> str:
        base = os.environ.get("PUBLIC_BASE_URL", "http://localhost:4000")
        return f"{base}/files/{key}"


class ExtendedS3Storage(S3Storage):
    """Extends S3Storage with upload() and download() by key."""

    def upload(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        """Upload raw bytes at an explicit key."""
        self.client.put_object(
            Bucket      = self.bucket,
            Key         = key,
            Body        = data,
            ContentType = content_type,
        )
        return key

    def download(self, key: str) -> bytes:
        """Download by explicit key."""
        obj = self.client.get_object(Bucket=self.bucket, Key=key)
        return obj["Body"].read()

    def signed_url(self, key: str, expires: int = 3600) -> str:
        return self.client.generate_presigned_url(
            "get_object",
            Params    = {"Bucket": self.bucket, "Key": key},
            ExpiresIn = expires,
        )


_extended_storage = None


def get_storage():
    """Return the extended storage backend (singleton)."""
    global _extended_storage
    if _extended_storage is None:
        backend = os.environ.get("STORAGE_BACKEND", "local").lower()
        if backend in ("s3", "r2", "minio"):
            _extended_storage = ExtendedS3Storage()
        else:
            _extended_storage = ExtendedLocalStorage()
    return _extended_storage
