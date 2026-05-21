"""
utils/files.py
File management utilities: temp paths, IDs, cleanup scheduling
"""

import os
import uuid
import threading
import time

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UPLOAD_DIR = os.path.join(BASE_DIR, "temp", "uploads")
OUTPUT_DIR = os.path.join(BASE_DIR, "temp", "output")

# Ensure directories exist on import
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)


def generate_id() -> str:
    """Generate a short unique ID for filenames."""
    return uuid.uuid4().hex[:12]


def get_upload_path(filename: str = "") -> str:
    """Return path inside temp/uploads/."""
    if filename:
        return os.path.join(UPLOAD_DIR, filename)
    return UPLOAD_DIR


def get_output_path(filename: str = "") -> str:
    """Return path inside temp/output/."""
    if filename:
        return os.path.join(OUTPUT_DIR, filename)
    return OUTPUT_DIR


def schedule_cleanup(paths: list, delay_seconds: int = 60):
    """
    Delete files after delay_seconds in a background thread.
    Safe: ignores files that are already gone.
    """
    def _delete():
        time.sleep(delay_seconds)
        for path in paths:
            try:
                if path and os.path.exists(path):
                    os.remove(path)
            except Exception as e:
                print(f"[cleanup] Could not delete {path}: {e}")

    t = threading.Thread(target=_delete, daemon=True)
    t.start()


def format_bytes(size: int) -> str:
    """Human-readable file size."""
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}TB"


def safe_filename(original: str) -> str:
    """Strip path components, keep extension, prepend unique ID."""
    ext = os.path.splitext(original)[1].lower() or ".pdf"
    return f"{generate_id()}{ext}"
