"""
routes/thumbnails.py
POST /api/thumbnails  — render all pages as base64 JPEG thumbnails.

Used by the visual editors: Delete Pages, Reorder Pages, Split PDF, Rotate Pages.
Uses PyMuPDF (fitz) for fast, accurate rendering.
Falls back to placeholders if fitz is unavailable.
"""

import io, base64
from flask import Blueprint, request, jsonify
from middleware.validate import validate_single_pdf
from utils.files import safe_filename, get_upload_path, schedule_cleanup

bp = Blueprint("thumbnails", __name__)


def _render(pdf_path: str, max_width: int = 220, max_pages: int = 100) -> list:
    """Render each page as a base64 JPEG. Returns [{page, data, width, height}]."""
    try:
        import fitz
        from PIL import Image

        doc    = fitz.open(pdf_path)
        total  = min(len(doc), max_pages)
        # Scale to target width (PDF native = 72 dpi)
        scale  = max_width / (doc[0].rect.width or 612)
        mat    = fitz.Matrix(scale, scale)
        result = []

        for i in range(total):
            page = doc[i]
            pix  = page.get_pixmap(matrix=mat, alpha=False)
            img  = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            buf  = io.BytesIO()
            img.save(buf, "JPEG", quality=72, optimize=True)
            result.append({
                "page":   i + 1,
                "data":   base64.b64encode(buf.getvalue()).decode(),
                "width":  pix.width,
                "height": pix.height,
            })

        doc.close()
        return result

    except Exception as e:
        # Fallback: blank placeholders so the UI still renders
        try:
            from pypdf import PdfReader
            total = min(len(PdfReader(pdf_path).pages), max_pages)
        except Exception:
            total = 1
        return [{"page": i + 1, "data": None, "width": 220, "height": 285}
                for i in range(total)]


@bp.route("/api/thumbnails", methods=["POST"])
@validate_single_pdf
def generate_thumbnails():
    file       = request.files["file"]
    input_path = get_upload_path(safe_filename(file.filename))
    file.save(input_path)

    try:
        thumbs = _render(input_path)
        schedule_cleanup([input_path], delay_seconds=180)
        return jsonify({
            "success":     True,
            "total_pages": len(thumbs),
            "thumbnails":  thumbs,
        })
    except Exception as e:
        schedule_cleanup([input_path], delay_seconds=10)
        return jsonify({"error": f"Could not render thumbnails: {e}"}), 500
