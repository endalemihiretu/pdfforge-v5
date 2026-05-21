"""
routes/redact.py
Redaction endpoints — permanent text and area redaction.
Uses the same pattern as existing routes (validate_single_pdf + save_file).
"""

import json
from flask import Blueprint, request, jsonify
from middleware.validate import validate_single_pdf
from services.redaction_service import redact_text, redact_areas
from services.storage_service import save_file
from utils.files import safe_filename, get_upload_path, schedule_cleanup

bp = Blueprint("redact", __name__)


@bp.route("/api/redact-pdf", methods=["POST"])
@validate_single_pdf
def redact():
    """Permanently redact text or rectangular areas from a PDF."""
    file = request.files["file"]
    mode = request.form.get("mode", "text")   # 'text' or 'areas'

    fill_raw = request.form.get("fill_color", "[0,0,0]")
    try:
        fill_color = json.loads(fill_raw)
    except Exception:
        fill_color = [0, 0, 0]

    opts = {
        "fill_color":     fill_color,
        "case_sensitive": request.form.get("case_sensitive", "false").lower() == "true",
    }

    pages_raw = request.form.get("pages", "")
    if pages_raw:
        try:
            opts["pages"] = [int(p) for p in pages_raw.split(",") if p.strip().isdigit()]
        except Exception:
            pass

    input_path = get_upload_path(safe_filename(file.filename))
    file.save(input_path)

    try:
        if mode == "areas":
            areas_raw = request.form.get("areas", "[]")
            areas     = json.loads(areas_raw)
            if not areas:
                schedule_cleanup([input_path], delay_seconds=5)
                return jsonify({"error": "No areas provided for redaction."}), 400
            result = redact_areas(input_path, areas, opts)
        else:
            terms_raw = request.form.get("terms", "[]")
            try:
                terms = json.loads(terms_raw)
            except Exception:
                terms = [t.strip() for t in terms_raw.split(",") if t.strip()]
            if not terms:
                schedule_cleanup([input_path], delay_seconds=5)
                return jsonify({"error": "No search terms provided for redaction."}), 400
            result = redact_text(input_path, terms, opts)

        file_info = save_file(result["output_path"], "redacted.pdf", tool_used="redact")
        schedule_cleanup([input_path, result["output_path"]], delay_seconds=60)

        return jsonify({
            "success":   True,
            "operation": "redact",
            "file":      file_info,
            "url":       file_info.get("url"),
            "filename":  file_info.get("filename", "redacted.pdf"),
            "message":   f"Redaction complete — content permanently removed.",
            **{k: v for k, v in result.items() if k != "output_path"},
        })
    except Exception as e:
        schedule_cleanup([input_path], delay_seconds=5)
        return jsonify({"error": str(e)}), 500
