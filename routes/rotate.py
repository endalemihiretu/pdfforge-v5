"""
routes/rotate.py
POST /api/rotate-pdf

Supports:
  - Rotate all pages by one angle (angle + no pages param)
  - Rotate specific pages (angle + pages=1,3,5)
  - Per-page rotation map (rotations JSON: {"1":90,"3":180})
    Used by the visual rotate editor.
"""

import json
from flask import Blueprint, request, jsonify
from middleware.validate import validate_single_pdf
from services.pdf_service import rotate_pdf, rotate_pdf_per_page
from services.storage_service import save_file
from utils.files import safe_filename, get_upload_path, schedule_cleanup

bp = Blueprint("rotate", __name__)


@bp.route("/api/rotate-pdf", methods=["POST"])
@validate_single_pdf
def rotate_pdf_route():
    file = request.files["file"]

    # Per-page rotation map takes priority (from visual editor)
    rotations_raw = request.form.get("rotations", "").strip()
    pages_raw     = request.form.get("pages", "").strip()

    try:
        angle = int(request.form.get("angle", 90))
    except ValueError:
        angle = 90

    if angle not in (90, 180, 270):
        angle = 90

    input_path = get_upload_path(safe_filename(file.filename))
    file.save(input_path)

    try:
        if rotations_raw:
            # Visual editor sent per-page map: {"1":90,"2":180,...}
            raw_map   = json.loads(rotations_raw)
            rotations = {int(k): int(v) for k, v in raw_map.items() if v and int(v) in (90,180,270)}
            output_path = rotate_pdf_per_page(input_path, rotations)
            pages_affected = len(rotations)
        else:
            # Standard: rotate all or specific pages by one angle
            pages = []
            if pages_raw:
                pages = [int(p.strip()) for p in pages_raw.split(",") if p.strip().isdigit()]
            output_path    = rotate_pdf(input_path, angle=angle, page_numbers=pages or None)
            pages_affected = len(pages) if pages else "all"

        file_info = save_file(output_path, "rotated.pdf")
        schedule_cleanup([input_path, output_path], delay_seconds=60)

        return jsonify({
            "success":         True,
            "operation":       "rotate",
            "file":            file_info,
            "angle":           angle,
            "pages_affected":  pages_affected,
            "message":         f"Pages rotated successfully",
        })

    except Exception as e:
        schedule_cleanup([input_path], delay_seconds=5)
        return jsonify({"error": str(e)}), 500
