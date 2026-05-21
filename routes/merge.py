"""
routes/merge.py
POST /api/merge-pdf
"""

from flask import Blueprint, request, jsonify
from middleware.validate import validate_multiple_pdfs
from services.pdf_service import merge_pdfs
from services.storage_service import save_file
from utils.files import safe_filename, get_upload_path, schedule_cleanup

bp = Blueprint("merge", __name__)


@bp.route("/api/merge-pdf", methods=["POST"])
@validate_multiple_pdfs(min_files=2, max_files=20)
def merge_pdf_route():
    files = request.files.getlist("files")

    input_paths = []
    for file in files:
        dest = get_upload_path(safe_filename(file.filename))
        file.save(dest)
        input_paths.append(dest)

    output_path = merge_pdfs(input_paths)
    file_info   = save_file(output_path, "merged.pdf")
    schedule_cleanup(input_paths + [output_path], delay_seconds=30)

    return jsonify({
        "success":   True,
        "operation": "merge",
        "file":      file_info,
        "message":   f"Merged {len(files)} PDFs successfully",
    })
