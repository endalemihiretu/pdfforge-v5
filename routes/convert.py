"""
routes/convert.py
POST /api/pdf-to-word
"""

from flask import Blueprint, request, jsonify
from middleware.validate import validate_single_pdf
from services.convert_service import convert_pdf_to_word
from services.storage_service import save_file
from utils.files import safe_filename, get_upload_path, schedule_cleanup

bp = Blueprint("convert", __name__)


@bp.route("/api/pdf-to-word", methods=["POST"])
@validate_single_pdf
def pdf_to_word_route():
    file = request.files["file"]

    options = {
        "use_ocr":       request.form.get("use_ocr",       "false").lower() == "true",
        "detect_tables": request.form.get("detect_tables", "true").lower()  == "true",
        "use_ai":        request.form.get("use_ai",        "false").lower() == "true",
    }

    input_path = get_upload_path(safe_filename(file.filename))
    file.save(input_path)

    result    = convert_pdf_to_word(input_path, options)
    file_info = save_file(result["output_path"], "converted.docx")
    schedule_cleanup([input_path, result["output_path"]], delay_seconds=30)

    return jsonify({
        "success":   True,
        "operation": "pdf-to-word",
        "file":      file_info,
        "pages":     result["pages"],
        "ocr_used":  result["ocr_used"],
        "ai_used":   result["ai_used"],
        "message":   f"Converted {result['pages']}-page PDF to Word",
    })
