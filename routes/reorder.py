"""
routes/reorder.py
POST /api/reorder-pdf
"""

from flask import Blueprint, request, jsonify
from middleware.validate import validate_single_pdf
from services.pdf_service import reorder_pages, get_page_count
from services.storage_service import save_file
from utils.files import safe_filename, get_upload_path, schedule_cleanup

bp = Blueprint("reorder", __name__)


@bp.route("/api/reorder-pdf", methods=["POST"])
@validate_single_pdf
def reorder_pdf_route():
    file      = request.files["file"]
    order_raw = request.form.get("order", "").strip()

    if not order_raw:
        return jsonify({"error": "Provide 'order': all pages in new order, e.g. 3,1,2"}), 400

    order = [int(p.strip()) for p in order_raw.split(",") if p.strip().isdigit()]
    if not order:
        return jsonify({"error": "No valid page numbers in order"}), 400

    input_path = get_upload_path(safe_filename(file.filename))
    file.save(input_path)

    total = get_page_count(input_path)
    if len(order) != total:
        schedule_cleanup([input_path])
        return jsonify({
            "error": f"'order' must list all {total} pages exactly once. Got {len(order)} values."
        }), 400

    output_path = reorder_pages(input_path, order)
    file_info   = save_file(output_path, "reordered.pdf")
    schedule_cleanup([input_path, output_path], delay_seconds=30)

    return jsonify({
        "success":   True,
        "operation": "reorder",
        "file":      file_info,
        "new_order": order,
        "message":   "Pages reordered successfully",
    })
