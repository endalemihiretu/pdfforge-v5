"""
routes/images.py
POST /api/pdf-to-images
"""

from flask import Blueprint, request, jsonify
from middleware.validate import validate_single_pdf
from services.image_service import pdf_to_images
from services.storage_service import save_file
from utils.files import safe_filename, get_upload_path, schedule_cleanup

bp = Blueprint("images", __name__)


@bp.route("/api/pdf-to-images", methods=["POST"])
@validate_single_pdf
def pdf_to_images_route():
    file = request.files["file"]
    fmt  = request.form.get("format", "png").lower()
    try:
        dpi = int(request.form.get("dpi", 150))
    except ValueError:
        dpi = 150

    input_path = get_upload_path(safe_filename(file.filename))
    file.save(input_path)

    result    = pdf_to_images(input_path, fmt=fmt, dpi=dpi)
    file_info = save_file(result["zip_path"], "pages.zip")
    schedule_cleanup([input_path, result["zip_path"]], delay_seconds=30)

    return jsonify({
        "success":    True,
        "operation":  "pdf-to-images",
        "file":       file_info,
        "page_count": result["page_count"],
        "format":     result["format"],
        "dpi":        result["dpi"],
        "message":    f"Exported {result['page_count']} pages as {fmt.upper()}",
    })
