"""
middleware/validate.py
Request validation: MIME type, file signature, size limits.
"""

import os
from functools import wraps
from flask import request, jsonify

MAX_SIZE_MB  = int(os.environ.get("MAX_FILE_SIZE_MB", 20))
MAX_SIZE_BYTES = MAX_SIZE_MB * 1024 * 1024
PDF_MAGIC    = b"%PDF"


def _is_valid_pdf(file_bytes: bytes) -> bool:
    """Check the PDF magic bytes (%PDF header)."""
    return file_bytes[:4] == PDF_MAGIC


def validate_single_pdf(f):
    """
    Decorator: validates that exactly one PDF was uploaded
    in the 'file' field. Attaches validated path to g.
    """
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "file" not in request.files:
            return jsonify({"error": "No file uploaded. Use field name 'file'."}), 400

        file = request.files["file"]

        if not file.filename:
            return jsonify({"error": "Empty filename."}), 400

        if not file.filename.lower().endswith(".pdf"):
            return jsonify({"error": "Only PDF files are accepted."}), 400

        # Read first 4 bytes to check magic
        header = file.stream.read(4)
        file.stream.seek(0)
        if not _is_valid_pdf(header):
            return jsonify({"error": "File is not a valid PDF (bad signature)."}), 400

        # Check size
        file.stream.seek(0, 2)
        size = file.stream.tell()
        file.stream.seek(0)
        if size > MAX_SIZE_BYTES:
            return jsonify({
                "error": f"File exceeds {MAX_SIZE_MB}MB limit ({size // (1024*1024)}MB received)."
            }), 413

        return f(*args, **kwargs)
    return wrapper


def validate_multiple_pdfs(min_files: int = 2, max_files: int = 20):
    """
    Decorator factory: validates multiple PDFs uploaded
    in the 'files' field.
    """
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            files = request.files.getlist("files")

            if len(files) < min_files:
                return jsonify({
                    "error": f"Please upload at least {min_files} PDF files."
                }), 400

            if len(files) > max_files:
                return jsonify({
                    "error": f"Maximum {max_files} files allowed."
                }), 400

            for file in files:
                if not file.filename.lower().endswith(".pdf"):
                    return jsonify({
                        "error": f"'{file.filename}' is not a PDF."
                    }), 400

                header = file.stream.read(4)
                file.stream.seek(0)
                if not _is_valid_pdf(header):
                    return jsonify({
                        "error": f"'{file.filename}' is not a valid PDF."
                    }), 400

                file.stream.seek(0, 2)
                size = file.stream.tell()
                file.stream.seek(0)
                if size > MAX_SIZE_BYTES:
                    return jsonify({
                        "error": f"'{file.filename}' exceeds {MAX_SIZE_MB}MB limit."
                    }), 413

            return f(*args, **kwargs)
        return wrapper
    return decorator


# ── Aliases for backward compatibility ────────────────────────────────────────
# Some older route files may import these names
require_pdf = validate_single_pdf

def handle_upload(request_obj):
    """
    Legacy helper: save uploaded 'file' to temp dir.
    Returns (path, cleanup_fn).  Raises 400 if no file.
    NOTE: New routes use @validate_single_pdf + manual save instead.
    """
    import tempfile, os
    from flask import abort

    if "file" not in request_obj.files:
        abort(400, description="No file uploaded. Use field name 'file'.")

    f    = request_obj.files["file"]
    ext  = os.path.splitext(f.filename or "file.pdf")[1].lower() or ".pdf"
    tmp  = tempfile.NamedTemporaryFile(suffix=ext, delete=False)
    f.save(tmp.name)
    tmp.close()

    def cleanup():
        try:
            if os.path.exists(tmp.name):
                os.unlink(tmp.name)
        except Exception:
            pass

    return tmp.name, cleanup
