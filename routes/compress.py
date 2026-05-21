"""
routes/compress.py
POST /api/compress-pdf

Uses PyMuPDF (fitz) to resample embedded images + pikepdf object-stream
compression for meaningful, real file size reductions.

Levels:
  low    → quality=82, max 1800px, no grayscale conversion
  medium → quality=60, max 1200px, no grayscale conversion  (default)
  high   → quality=35, max 600px,  grayscale image conversion
"""

from flask import Blueprint, request, jsonify
from middleware.validate import validate_single_pdf
from services.pdf_service import compress_pdf
from services.storage_service import save_file
from utils.files import safe_filename, get_upload_path, schedule_cleanup

bp = Blueprint("compress", __name__)


@bp.route("/api/compress-pdf", methods=["POST"])
@validate_single_pdf
def compress_pdf_route():
    file  = request.files["file"]
    level = request.form.get("level", "medium").lower()
    if level not in ("low", "medium", "high"):
        level = "medium"

    input_path = get_upload_path(safe_filename(file.filename))
    file.save(input_path)

    try:
        result = compress_pdf(input_path, level=level)

        file_info = save_file(
            result["output_path"], "compressed.pdf", tool_used="compress"
        )
        schedule_cleanup([input_path, result["output_path"]], delay_seconds=60)

        # Add size info directly to file_info for frontend chips
        file_info["size_bytes"]    = result["compressed_size"]
        file_info["original_size"] = result["original_size"]

        return jsonify({
            "success":          True,
            "operation":        "compress",
            "file":             file_info,
            "reduction_pct":    result["reduction_pct"],
            "original_size":    result["original_size"],
            "compressed_size":  result["compressed_size"],
            "images_processed": result["images_processed"],
            "level":            level,
            "message": (
                f"Compressed by {result['reduction_pct']}% "
                f"({result['images_processed']} images resampled)"
                if result["images_processed"]
                else f"Compressed by {result['reduction_pct']}% "
                     f"(stream optimisation applied)"
            ),
        })

    except Exception as e:
        schedule_cleanup([input_path], delay_seconds=5)
        return jsonify({"error": str(e)}), 500
