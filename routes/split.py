"""
routes/split.py
POST /api/split-pdf
"""

from flask import Blueprint, request, jsonify
from middleware.validate import validate_single_pdf
from services.pdf_service import split_pdf, split_pdf_by_range, get_page_count
from services.storage_service import save_file
from utils.files import safe_filename, get_upload_path, schedule_cleanup

bp = Blueprint("split", __name__)


@bp.route("/api/split-pdf", methods=["POST"])
@validate_single_pdf
def split_pdf_route():
    file       = request.files["file"]
    page_range = request.form.get("page_range", "").strip()
    pages_raw  = request.form.get("pages", "").strip()

    input_path = get_upload_path(safe_filename(file.filename))
    file.save(input_path)
    total = get_page_count(input_path)

    if page_range:
        output_path = split_pdf_by_range(input_path, page_range)
    elif pages_raw:
        page_list = [int(p.strip()) for p in pages_raw.split(",") if p.strip().isdigit()]
        if not page_list:
            schedule_cleanup([input_path])
            return jsonify({"error": "No valid page numbers provided"}), 400
        output_path = split_pdf(input_path, page_list)
    else:
        schedule_cleanup([input_path])
        return jsonify({"error": "Provide 'pages' (e.g. 1,3) or 'page_range' (e.g. 1-3,5)"}), 400

    file_info = save_file(output_path, "split.pdf")
    schedule_cleanup([input_path, output_path], delay_seconds=30)

    return jsonify({
        "success":   True,
        "operation": "split",
        "file":      file_info,
        "message":   f"Extracted pages from {total}-page PDF",
    })
