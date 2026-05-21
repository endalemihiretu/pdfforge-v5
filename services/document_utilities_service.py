"""
services/document_utilities_service.py
Document utilities:
  - Add page numbers
  - Crop PDF pages
  - PDF repair / recovery
  - Compare two PDFs (text diff)
"""

import fitz
import difflib
import pdfplumber
from utils.files import generate_id, get_output_path


# ─── ADD PAGE NUMBERS ─────────────────────────────────────────────────────────

def add_page_numbers(input_path: str, options: dict = None) -> str:
    """
    Stamp page numbers on every page.

    options:
      position    (str)   — 'bottom-center'|'bottom-right'|'bottom-left'|'top-center'
      font_size   (int)   — default 11
      color       (str)   — hex, default '#444444'
      start_num   (int)   — first number (default 1)
      prefix      (str)   — e.g. 'Page ' -> 'Page 1'
      suffix      (str)   — e.g. ' of N'
      pages       (list)  — 1-indexed; None = all
    """
    opts       = options or {}
    position   = opts.get("position",   "bottom-center")
    font_size  = opts.get("font_size",  11)
    color_hex  = opts.get("color",      "#444444").lstrip("#")
    start_num  = int(opts.get("start_num",  1))
    prefix     = opts.get("prefix",     "")
    suffix     = opts.get("suffix",     "")
    page_nums  = opts.get("pages",      None)

    r = int(color_hex[0:2], 16) / 255
    g = int(color_hex[2:4], 16) / 255
    b = int(color_hex[4:6], 16) / 255

    doc     = fitz.open(input_path)
    total   = len(doc)
    targets = _resolve_pages(page_nums, total)

    for idx, page in enumerate(doc):
        if (idx + 1) not in targets:
            continue

        pw, ph = page.rect.width, page.rect.height
        label  = f"{prefix}{idx + start_num}{suffix}"

        pos = _page_num_position(position, pw, ph, font_size)
        align = _page_num_align(position)

        page.insert_text(pos, label, fontsize=font_size, color=(r, g, b))

    out = get_output_path(f"numbered_{generate_id()}.pdf")
    doc.save(out)
    doc.close()
    return out


def _page_num_position(preset, pw, ph, fs):
    margin = 24
    cx = pw / 2
    positions = {
        "bottom-center": (cx, ph - margin),
        "bottom-right":  (pw - margin * 2, ph - margin),
        "bottom-left":   (margin,           ph - margin),
        "top-center":    (cx,               margin + fs),
        "top-right":     (pw - margin * 2,  margin + fs),
        "top-left":      (margin,            margin + fs),
    }
    return positions.get(preset, (cx, ph - margin))


def _page_num_align(preset):
    if "right" in preset:
        return 1
    if "left" in preset:
        return 0
    return 2


# ─── CROP PDF ─────────────────────────────────────────────────────────────────

def crop_pdf(input_path: str, crop_box: dict, options: dict = None) -> str:
    """
    Crop pages to a given box.

    crop_box: { x0, y0, x1, y1 } in PDF points (or percentages if use_percent=True)
    options:
      use_percent (bool)  — treat values as 0-100% of page dimensions
      pages       (list)  — 1-indexed; None = all
    """
    opts        = options or {}
    use_percent = opts.get("use_percent", False)
    page_nums   = opts.get("pages",       None)

    doc     = fitz.open(input_path)
    targets = _resolve_pages(page_nums, len(doc))

    for idx, page in enumerate(doc):
        if (idx + 1) not in targets:
            continue

        pw, ph = page.rect.width, page.rect.height

        if use_percent:
            x0 = pw * float(crop_box["x0"]) / 100
            y0 = ph * float(crop_box["y0"]) / 100
            x1 = pw * float(crop_box["x1"]) / 100
            y1 = ph * float(crop_box["y1"]) / 100
        else:
            x0, y0 = float(crop_box["x0"]), float(crop_box["y0"])
            x1, y1 = float(crop_box["x1"]), float(crop_box["y1"])

        rect = fitz.Rect(x0, y0, x1, y1)
        page.set_cropbox(rect)

    out = get_output_path(f"cropped_{generate_id()}.pdf")
    doc.save(out, garbage=4, deflate=True)
    doc.close()
    return out


# ─── REPAIR PDF ───────────────────────────────────────────────────────────────

def repair_pdf(input_path: str) -> dict:
    """
    Attempt to repair/recover a corrupt PDF using PyMuPDF's repair flag.
    Returns output_path and any warnings found.
    """
    warnings = []
    try:
        doc = fitz.open(input_path)
    except Exception as e:
        # Try with repair flag
        try:
            doc = fitz.open(input_path, filetype="pdf")
        except Exception as e2:
            raise ValueError(f"Cannot open or repair PDF: {e2}")

    if doc.is_repaired:
        warnings.append("PDF was repaired during opening")

    # Re-linearise and clean up
    out = get_output_path(f"repaired_{generate_id()}.pdf")
    doc.save(out, garbage=4, deflate=True, clean=True, linear=False)
    page_count = len(doc)
    doc.close()

    return {
        "output_path": out,
        "page_count":  page_count,
        "warnings":    warnings,
        "repaired":    True,
    }


# ─── COMPARE TWO PDFs ─────────────────────────────────────────────────────────

def compare_pdfs(path_a: str, path_b: str) -> dict:
    """
    Compare two PDFs page by page using text diff.
    Returns a list of differences with page numbers and change stats.
    """
    texts_a = _extract_pages_text(path_a)
    texts_b = _extract_pages_text(path_b)

    max_pages  = max(len(texts_a), len(texts_b))
    diffs      = []
    added      = 0
    removed    = 0
    unchanged  = 0

    for i in range(max_pages):
        ta = texts_a[i] if i < len(texts_a) else ""
        tb = texts_b[i] if i < len(texts_b) else ""

        lines_a = ta.splitlines()
        lines_b = tb.splitlines()

        matcher = difflib.SequenceMatcher(None, lines_a, lines_b)
        ratio   = round(matcher.ratio(), 3)

        page_diffs = []
        for opcode, a0, a1, b0, b1 in matcher.get_opcodes():
            if opcode == "equal":
                unchanged += (a1 - a0)
            elif opcode == "insert":
                added += (b1 - b0)
                page_diffs.append({
                    "type":  "added",
                    "lines": lines_b[b0:b1],
                })
            elif opcode == "delete":
                removed += (a1 - a0)
                page_diffs.append({
                    "type":  "removed",
                    "lines": lines_a[a0:a1],
                })
            elif opcode == "replace":
                removed += (a1 - a0)
                added   += (b1 - b0)
                page_diffs.append({
                    "type":     "changed",
                    "old_lines": lines_a[a0:a1],
                    "new_lines": lines_b[b0:b1],
                })

        diffs.append({
            "page":       i + 1,
            "similarity": ratio,
            "identical":  ratio == 1.0,
            "changes":    page_diffs,
        })

    total_lines = added + removed + unchanged
    overall_sim = round(unchanged / total_lines, 3) if total_lines else 1.0

    return {
        "pages_compared":  max_pages,
        "pages_a":         len(texts_a),
        "pages_b":         len(texts_b),
        "overall_similarity": overall_sim,
        "lines_added":    added,
        "lines_removed":  removed,
        "lines_unchanged": unchanged,
        "diffs":          diffs,
    }


def _extract_pages_text(path: str) -> list:
    pages = []
    try:
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                pages.append(page.extract_text() or "")
    except Exception:
        pass
    return pages


def _resolve_pages(page_nums, total: int) -> set:
    if not page_nums:
        return set(range(1, total + 1))
    return {p for p in page_nums if 1 <= p <= total}
