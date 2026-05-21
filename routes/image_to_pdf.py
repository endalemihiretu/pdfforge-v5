"""
routes/image_to_pdf.py
POST /api/images-to-pdf

Accepts multiple image uploads and converts them to a single PDF.
Supported formats: JPG, PNG, WEBP, BMP, TIFF, GIF.
"""

import os
from pathlib import Path
from flask import Blueprint, request, jsonify
from services.image_to_pdf_service import images_to_pdf, SUPPORTED_EXTS
from services.storage_service import save_file
from utils.files import safe_filename, get_upload_path, schedule_cleanup, generate_id

bp = Blueprint("image_to_pdf", __name__)

MAX_IMAGES     = 40
MAX_SIZE_MB    = int(os.environ.get("MAX_FILE_SIZE_MB", 50))
MAX_SIZE_BYTES = MAX_SIZE_MB * 1024 * 1024


@bp.route("/api/images-to-pdf", methods=["POST"])
def images_to_pdf_route():
    files = request.files.getlist("files")

    if not files or len(files) == 0:
        return jsonify({"error": "No images uploaded. Use field name 'files'."}), 400
    if len(files) > MAX_IMAGES:
        return jsonify({"error": f"Maximum {MAX_IMAGES} images allowed."}), 400

    # Validate all files
    for f in files:
        ext = Path(f.filename).suffix.lower() if f.filename else ""
        if ext not in SUPPORTED_EXTS:
            return jsonify({
                "error": f"'{f.filename}' is not a supported image format. "
                         f"Accepted: {', '.join(SUPPORTED_EXTS)}"
            }), 400
        f.stream.seek(0, 2)
        size = f.stream.tell()
        f.stream.seek(0)
        if size > MAX_SIZE_BYTES:
            return jsonify({
                "error": f"'{f.filename}' exceeds the {MAX_SIZE_MB}MB size limit."
            }), 413

    page_size   = request.form.get("page_size",   "a4").lower()
    orientation = request.form.get("orientation", "portrait").lower()
    try:
        margin_mm = int(request.form.get("margin_mm", 10))
        margin_mm = max(0, min(margin_mm, 50))
    except ValueError:
        margin_mm = 10

    # Save uploaded images
    input_paths = []
    uid         = generate_id()
    for i, f in enumerate(files):
        ext  = Path(f.filename).suffix.lower() if f.filename else ".jpg"
        dest = get_upload_path(f"{uid}_img{i:03d}{ext}")
        f.save(dest)
        input_paths.append(dest)

    try:
        result    = images_to_pdf(input_paths, page_size=page_size, orientation=orientation, margin_mm=margin_mm)
        file_info = save_file(result["output_path"], "document.pdf")
        schedule_cleanup(input_paths + [result["output_path"]], delay_seconds=60)

        return jsonify({
            "success":     True,
            "operation":   "images-to-pdf",
            "file":        file_info,
            "page_count":  result["page_count"],
            "page_size":   result["page_size"],
            "orientation": result["orientation"],
            "message":     f"Combined {result['page_count']} image{'s' if result['page_count'] > 1 else ''} into PDF",
        })
    except Exception as e:
        schedule_cleanup(input_paths, delay_seconds=5)
        return jsonify({"error": str(e)}), 500
