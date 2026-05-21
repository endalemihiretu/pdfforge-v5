"""
services/redaction_service.py
PDF Redaction — permanently removes content (not just visually overlays).

Uses PyMuPDF for permanent content removal + metadata cleanup.
Text search redaction and area (rect) redaction supported.
"""

import fitz
from utils.files import generate_id, get_output_path


def redact_text(input_path: str, search_terms: list[str], options: dict = None) -> dict:
    """
    Search for text patterns and permanently redact all occurrences.

    options:
      case_sensitive (bool)   — default False
      whole_word     (bool)   — default False
      fill_color     (tuple)  — RGB 0-1 floats, default (0,0,0) black
      pages          (list)   — 1-indexed; None = all pages
    """
    opts           = options or {}
    case_sensitive = opts.get("case_sensitive", False)
    fill_color     = tuple(opts.get("fill_color", [0, 0, 0]))
    page_nums      = opts.get("pages", None)

    doc     = fitz.open(input_path)
    targets = _resolve_pages(page_nums, len(doc))
    total_redacted = 0

    for idx, page in enumerate(doc):
        if (idx + 1) not in targets:
            continue

        for term in search_terms:
            flags = 0 if case_sensitive else fitz.TEXT_DEHYPHENATE
            hits  = page.search_for(term, quads=True)
            for quad in hits:
                annot = page.add_redact_annot(quad, fill=fill_color)
                total_redacted += 1

        # Apply redactions permanently
        page.apply_redactions()

    # Strip metadata
    doc.set_metadata({
        "title": "", "author": "", "subject": "",
        "keywords": "", "creator": "", "producer": "",
        "creationDate": "", "modDate": "",
    })

    out = get_output_path(f"redacted_{generate_id()}.pdf")
    doc.save(out, garbage=4, deflate=True, clean=True)
    doc.close()

    return {
        "output_path":    out,
        "terms_redacted": len(search_terms),
        "total_instances": total_redacted,
    }


def redact_areas(input_path: str, areas: list[dict], options: dict = None) -> dict:
    """
    Redact rectangular areas on specific pages.

    areas: list of { page: int(1-indexed), x0, y0, x1, y1 }
    options:
      fill_color (tuple) — RGB 0-1, default (0,0,0)
    """
    opts       = options or {}
    fill_color = tuple(opts.get("fill_color", [0, 0, 0]))

    doc = fitz.open(input_path)
    pages_affected = set()

    for area in areas:
        page_num = int(area.get("page", 1))
        if page_num < 1 or page_num > len(doc):
            continue

        page = doc[page_num - 1]
        rect = fitz.Rect(
            float(area["x0"]),
            float(area["y0"]),
            float(area["x1"]),
            float(area["y1"]),
        )
        page.add_redact_annot(rect, fill=fill_color)
        pages_affected.add(page_num)

    for page_num in pages_affected:
        doc[page_num - 1].apply_redactions()

    # Strip metadata
    doc.set_metadata({
        "title": "", "author": "", "subject": "",
        "keywords": "", "creator": "", "producer": "",
        "creationDate": "", "modDate": "",
    })

    out = get_output_path(f"redacted_{generate_id()}.pdf")
    doc.save(out, garbage=4, deflate=True, clean=True)
    doc.close()

    return {
        "output_path":     out,
        "areas_redacted":  len(areas),
        "pages_affected":  len(pages_affected),
    }


def _resolve_pages(page_nums, total: int) -> set:
    if not page_nums:
        return set(range(1, total + 1))
    return {p for p in page_nums if 1 <= p <= total}
