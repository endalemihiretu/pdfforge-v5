"""
routes/security.py
PDF Security endpoints — protect, unlock, permissions check.
Uses the same pattern as existing routes (validate_single_pdf + save_file).
"""

from flask import Blueprint, request, jsonify
from middleware.validate import validate_single_pdf
from services.security_service import protect_pdf, unlock_pdf, check_encryption
from services.storage_service import save_file
from utils.files import safe_filename, get_upload_path, schedule_cleanup

bp = Blueprint("security", __name__)


@bp.route("/api/protect-pdf", methods=["POST"])
@validate_single_pdf
def protect():
    """Password-protect a PDF with AES-256 encryption."""
    file = request.files["file"]

    password = request.form.get("password", "")
    if not password:
        return jsonify({"error": "A password is required to protect the PDF."}), 400

    opts = {
        "user_password":  password,
        "owner_password": request.form.get("owner_password", "") or password,
        "allow_print":    request.form.get("allow_print",  "true").lower() == "true",
        "allow_copy":     request.form.get("allow_copy",   "true").lower() == "true",
        "allow_edit":     request.form.get("allow_edit",   "true").lower() == "true",
    }

    input_path = get_upload_path(safe_filename(file.filename))
    file.save(input_path)

    try:
        output_path = protect_pdf(input_path, opts)
        file_info   = save_file(output_path, "protected.pdf", tool_used="protect")
        schedule_cleanup([input_path, output_path], delay_seconds=60)

        return jsonify({
            "success":   True,
            "operation": "protect",
            "file":      file_info,
            "url":       file_info.get("url"),
            "filename":  file_info.get("filename", "protected.pdf"),
            "message":   "PDF protected with AES-256 encryption.",
        })
    except Exception as e:
        schedule_cleanup([input_path], delay_seconds=5)
        return jsonify({"error": str(e)}), 500


@bp.route("/api/unlock-pdf", methods=["POST"])
@validate_single_pdf
def unlock():
    """Remove password protection from a PDF."""
    file     = request.files["file"]
    password = request.form.get("password", "")

    input_path = get_upload_path(safe_filename(file.filename))
    file.save(input_path)

    try:
        output_path = unlock_pdf(input_path, password)
        file_info   = save_file(output_path, "unlocked.pdf", tool_used="unlock")
        schedule_cleanup([input_path, output_path], delay_seconds=60)

        return jsonify({
            "success":   True,
            "operation": "unlock",
            "file":      file_info,
            "url":       file_info.get("url"),
            "filename":  file_info.get("filename", "unlocked.pdf"),
            "message":   "Password removed successfully.",
        })
    except ValueError as e:
        schedule_cleanup([input_path], delay_seconds=5)
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        schedule_cleanup([input_path], delay_seconds=5)
        return jsonify({"error": str(e)}), 500


@bp.route("/api/check-pdf-security", methods=["POST"])
@validate_single_pdf
def check_security():
    """Check whether a PDF is encrypted."""
    file       = request.files["file"]
    input_path = get_upload_path(safe_filename(file.filename))
    file.save(input_path)

    try:
        info = check_encryption(input_path)
        schedule_cleanup([input_path], delay_seconds=10)
        return jsonify({"success": True, **info})
    except Exception as e:
        schedule_cleanup([input_path], delay_seconds=5)
        return jsonify({"error": str(e)}), 500
