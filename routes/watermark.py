"""
routes/watermark.py
Watermark endpoints — text and image watermarks.
Uses the same pattern as existing routes (validate_single_pdf + save_file).
"""

from flask import Blueprint, request, jsonify
from middleware.validate import validate_single_pdf
from services.watermark_service import add_text_watermark, add_image_watermark
from services.storage_service import save_file
from utils.files import safe_filename, get_upload_path, schedule_cleanup

bp = Blueprint("watermark", __name__)


@bp.route("/api/watermark-pdf", methods=["POST"])
@validate_single_pdf
def watermark():
    """Add a text or image watermark to every page of a PDF."""
    file    = request.files["file"]
    wm_type = request.form.get("type", "text")  # 'text' or 'image'

    opts = {
        "opacity":   float(request.form.get("opacity",   0.3)),
        "rotation":  float(request.form.get("rotation",  45)),
        "position":  request.form.get("position",  "center"),
        "font_size": int(request.form.get("font_size", 48)),
        "color":     request.form.get("color",     "#888888"),
    }

    # Optional per-page targeting
    pages_raw = request.form.get("pages", "")
    if pages_raw:
        try:
            opts["pages"] = [int(p) for p in pages_raw.split(",") if p.strip().isdigit()]
        except Exception:
            pass

    input_path = get_upload_path(safe_filename(file.filename))
    file.save(input_path)

    try:
        if wm_type == "image":
            wm_file = request.files.get("watermark_image")
            if not wm_file:
                schedule_cleanup([input_path], delay_seconds=5)
                return jsonify({"error": "watermark_image file is required for image watermarks."}), 400
            opts["scale"] = float(request.form.get("scale", 0.3))
            output_path   = add_image_watermark(input_path, wm_file.read(), opts)
        else:
            text = request.form.get("text", "CONFIDENTIAL")
            if not text.strip():
                schedule_cleanup([input_path], delay_seconds=5)
                return jsonify({"error": "Watermark text cannot be empty."}), 400
            output_path = add_text_watermark(input_path, text, opts)

        file_info = save_file(output_path, "watermarked.pdf", tool_used="watermark")
        schedule_cleanup([input_path, output_path], delay_seconds=60)

        return jsonify({
            "success":   True,
            "operation": "watermark",
            "file":      file_info,
            "url":       file_info.get("url"),
            "filename":  file_info.get("filename", "watermarked.pdf"),
            "message":   f"Watermark applied successfully.",
        })
    except Exception as e:
        schedule_cleanup([input_path], delay_seconds=5)
        return jsonify({"error": str(e)}), 500
