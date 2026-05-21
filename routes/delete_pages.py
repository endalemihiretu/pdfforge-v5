"""
routes/delete_pages.py
POST /api/delete-pages
"""

from flask import Blueprint, request, jsonify
from middleware.validate import validate_single_pdf
from services.pdf_service import delete_pages, get_page_count
from services.storage_service import save_file
from utils.files import safe_filename, get_upload_path, schedule_cleanup

bp = Blueprint("delete_pages", __name__)


@bp.route("/api/delete-pages", methods=["POST"])
@validate_single_pdf
def delete_pages_route():
    file      = request.files["file"]
    pages_raw = request.form.get("pages", "").strip()

    if not pages_raw:
        return jsonify({"error": "Provide 'pages': comma-separated numbers, e.g. 2,4,7"}), 400

    pages = [int(p.strip()) for p in pages_raw.split(",") if p.strip().isdigit()]
    if not pages:
        return jsonify({"error": "No valid page numbers provided"}), 400

    input_path = get_upload_path(safe_filename(file.filename))
    file.save(input_path)

    total = get_page_count(input_path)
    invalid = [p for p in pages if p < 1 or p > total]
    if invalid:
        schedule_cleanup([input_path])
        return jsonify({"error": f"Pages {invalid} are out of range. Document has {total} pages."}), 400

    output_path = delete_pages(input_path, pages)
    file_info   = save_file(output_path, "output.pdf")
    schedule_cleanup([input_path, output_path], delay_seconds=30)

    return jsonify({
        "success":       True,
        "operation":     "delete-pages",
        "file":          file_info,
        "deleted_pages": pages,
        "message":       f"Deleted {len(pages)} page(s) from {total}-page PDF",
    })
