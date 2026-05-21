"""
routes/utilities.py
Document utilities — page numbers, crop, repair, compare.
Uses the same pattern as existing routes (validate_single_pdf + save_file).
"""

import json
import os
import tempfile
from flask import Blueprint, request, jsonify
from middleware.validate import validate_single_pdf
from services.document_utilities_service import (
    add_page_numbers, crop_pdf, repair_pdf, compare_pdfs
)
from services.storage_service import save_file
from utils.files import safe_filename, get_upload_path, schedule_cleanup

bp = Blueprint("utilities", __name__)


@bp.route("/api/add-page-numbers", methods=["POST"])
@validate_single_pdf
def page_numbers():
    """Stamp page numbers onto every page of a PDF."""
    file = request.files["file"]

    opts = {
        "position":  request.form.get("position",  "bottom-center"),
        "font_size": int(request.form.get("font_size", 11)),
        "color":     request.form.get("color",     "#444444"),
        "start_num": int(request.form.get("start_num", 1)),
        "prefix":    request.form.get("prefix",    ""),
        "suffix":    request.form.get("suffix",    ""),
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
        output_path = add_page_numbers(input_path, opts)
        file_info   = save_file(output_path, "numbered.pdf", tool_used="page-numbers")
        schedule_cleanup([input_path, output_path], delay_seconds=60)

        return jsonify({
            "success":   True,
            "operation": "page-numbers",
            "file":      file_info,
            "url":       file_info.get("url"),
            "filename":  file_info.get("filename", "numbered.pdf"),
            "message":   "Page numbers added successfully.",
        })
    except Exception as e:
        schedule_cleanup([input_path], delay_seconds=5)
        return jsonify({"error": str(e)}), 500


@bp.route("/api/crop-pdf", methods=["POST"])
@validate_single_pdf
def crop():
    """Crop all (or selected) pages to a given bounding box."""
    file = request.files["file"]

    crop_box_raw = request.form.get("crop_box", "{}")
    try:
        crop_box = json.loads(crop_box_raw)
    except Exception:
        return jsonify({"error": "crop_box must be valid JSON: {\"x0\":0,\"y0\":0,\"x1\":595,\"y1\":842}"}), 400

    if not all(k in crop_box for k in ("x0", "y0", "x1", "y1")):
        return jsonify({"error": "crop_box must contain x0, y0, x1, y1."}), 400

    opts = {
        "use_percent": request.form.get("use_percent", "false").lower() == "true",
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
        output_path = crop_pdf(input_path, crop_box, opts)
        file_info   = save_file(output_path, "cropped.pdf", tool_used="crop")
        schedule_cleanup([input_path, output_path], delay_seconds=60)

        return jsonify({
            "success":   True,
            "operation": "crop",
            "file":      file_info,
            "url":       file_info.get("url"),
            "filename":  file_info.get("filename", "cropped.pdf"),
            "message":   "PDF cropped successfully.",
        })
    except Exception as e:
        schedule_cleanup([input_path], delay_seconds=5)
        return jsonify({"error": str(e)}), 500


@bp.route("/api/repair-pdf", methods=["POST"])
@validate_single_pdf
def repair():
    """Attempt to repair a corrupt or damaged PDF."""
    file       = request.files["file"]
    input_path = get_upload_path(safe_filename(file.filename))
    file.save(input_path)

    try:
        result    = repair_pdf(input_path)
        file_info = save_file(result["output_path"], "repaired.pdf", tool_used="repair")
        schedule_cleanup([input_path, result["output_path"]], delay_seconds=60)

        return jsonify({
            "success":    True,
            "operation":  "repair",
            "file":       file_info,
            "url":        file_info.get("url"),
            "filename":   file_info.get("filename", "repaired.pdf"),
            "page_count": result["page_count"],
            "warnings":   result["warnings"],
            "message":    "PDF repaired successfully.",
        })
    except ValueError as e:
        schedule_cleanup([input_path], delay_seconds=5)
        return jsonify({"error": str(e)}), 422
    except Exception as e:
        schedule_cleanup([input_path], delay_seconds=5)
        return jsonify({"error": str(e)}), 500


@bp.route("/api/compare-pdf", methods=["POST"])
def compare():
    """
    Compare two PDFs page-by-page using text diff.
    Expects multipart fields: file_a and file_b.
    No decorator used here since we need two files.
    """
    file_a = request.files.get("file_a")
    file_b = request.files.get("file_b")

    if not file_a or not file_b:
        return jsonify({"error": "Both file_a and file_b are required."}), 400

    path_a = get_upload_path(safe_filename(file_a.filename or "a.pdf"))
    path_b = get_upload_path(safe_filename(file_b.filename or "b.pdf"))
    file_a.save(path_a)
    file_b.save(path_b)

    try:
        result = compare_pdfs(path_a, path_b)
        schedule_cleanup([path_a, path_b], delay_seconds=30)

        return jsonify({
            "success": True,
            "operation": "compare",
            **result,
        })
    except Exception as e:
        schedule_cleanup([path_a, path_b], delay_seconds=5)
        return jsonify({"error": str(e)}), 500
