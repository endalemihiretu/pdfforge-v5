"""
ocr/pdf_to_docx.py
Enterprise scanned PDF → DOCX pipeline.

Pipeline:
  PDF bytes
  → rasterise pages (PyMuPDF / pdf2image)
  → preprocess images (deskew, denoise, contrast)
  → PaddleOCR / Tesseract OCR per page
  → PP-Structure table detection
  → python-docx DOCX reconstruction

Preserves:
  - Text paragraphs
  - Tables
  - Headings (heuristic detection)
  - Page structure
  - Fonts/sizes (best-effort)
"""
from __future__ import annotations
import io
import re
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def _is_heading(line: str) -> tuple[bool, int]:
    """
    Heuristic heading detection.
    Returns (is_heading, level 1-3).
    """
    line = line.strip()
    if not line:
        return False, 0

    # Short lines in ALL CAPS → likely heading
    if line.isupper() and 3 < len(line) < 80:
        return True, 1

    # Lines ending without punctuation, short, possibly title-cased
    if (len(line) < 60 and not line.endswith((".", ",", ";", ":"))
            and re.match(r"^[A-Z0-9]", line)):
        # Check for numbered headings: "1.", "1.1", "I.", "A."
        if re.match(r"^(\d+\.|\d+\.\d+|[A-Z]\.|[IVX]+\.)\s", line):
            return True, 2
        if line.istitle() and len(line) < 40:
            return True, 2

    return False, 0


def _lines_to_paragraphs(lines: list[str], min_line_len: int = 40) -> list[dict]:
    """
    Group OCR output lines into paragraphs.
    Returns list of {type: "heading"|"paragraph"|"listitem", text, level}.
    """
    paragraphs = []
    buf: list[str] = []

    def flush():
        if buf:
            text = " ".join(buf).strip()
            if text:
                paragraphs.append({"type": "paragraph", "text": text, "level": 0})
            buf.clear()

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            flush()
            continue

        is_hd, level = _is_heading(line)
        if is_hd:
            flush()
            paragraphs.append({"type": "heading", "text": line, "level": level})
            continue

        # List item heuristic
        if re.match(r"^[\•\-\*\–◦▪]\s+", line) or re.match(r"^\d+[\.\)]\s+", line):
            flush()
            paragraphs.append({
                "type": "listitem",
                "text": re.sub(r"^[\•\-\*\–◦▪\d\.]+\s*", "", line),
                "level": 0,
            })
            continue

        # Continuation: short line → probably same paragraph
        if buf and len(line) < min_line_len:
            buf.append(line)
        else:
            if buf and len(buf[-1]) >= min_line_len:
                buf.append(line)
            else:
                flush()
                buf.append(line)

    flush()
    return paragraphs


def _html_table_to_rows(html: str) -> list[list[str]]:
    """Parse an HTML table (from PP-Structure) into rows of cells."""
    try:
        from html.parser import HTMLParser

        class _TblParser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.rows: list[list[str]] = []
                self._row: list[str] = []
                self._cell = ""
                self._in_cell = False

            def handle_starttag(self, tag, attrs):
                if tag in ("tr",):
                    self._row = []
                if tag in ("td", "th"):
                    self._in_cell = True
                    self._cell = ""

            def handle_endtag(self, tag):
                if tag in ("td", "th"):
                    self._row.append(self._cell.strip())
                    self._in_cell = False
                if tag == "tr" and self._row:
                    self.rows.append(self._row)

            def handle_data(self, data):
                if self._in_cell:
                    self._cell += data

        p = _TblParser()
        p.feed(html)
        return p.rows
    except Exception:
        return []


def build_docx_from_ocr(pages: list[dict], tables: list[dict] | None = None) -> bytes:
    """
    Build a DOCX from OCR results.

    pages: list of {text, page_number}
    tables: list of {html, bbox, page}  (from PP-Structure)

    Returns DOCX as bytes.
    """
    from docx import Document
    from docx.shared import Pt, RGBColor, Inches
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    doc = Document()

    # Page margins
    for section in doc.sections:
        section.top_margin    = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin   = Inches(1.2)
        section.right_margin  = Inches(1.2)

    # Styles
    styles = doc.styles
    heading_sizes = {1: 16, 2: 13, 3: 11}

    def add_heading(text: str, level: int = 1):
        lvl = min(max(level, 1), 3)
        try:
            p = doc.add_heading(text, level=lvl)
        except Exception:
            p = doc.add_paragraph(text)
            run = p.runs[0] if p.runs else p.add_run(text)
            run.bold = True
            run.font.size = Pt(heading_sizes.get(lvl, 12))

    def add_paragraph_text(text: str):
        p = doc.add_paragraph(text)
        p.style.font.size = Pt(11)

    def add_list_item(text: str):
        doc.add_paragraph(text, style="List Bullet")

    def add_table_from_rows(rows: list[list[str]]):
        if not rows:
            return
        n_cols = max(len(r) for r in rows)
        tbl    = doc.add_table(rows=len(rows), cols=n_cols)
        tbl.style = "Table Grid"
        for i, row in enumerate(rows):
            for j, cell_text in enumerate(row):
                if j < n_cols:
                    cell = tbl.cell(i, j)
                    cell.text = cell_text
                    # Bold header row
                    if i == 0:
                        for run in cell.paragraphs[0].runs:
                            run.bold = True

    # Build table lookup by page
    tables_by_page: dict[int, list] = {}
    for t in (tables or []):
        pg = t.get("page", 0)
        tables_by_page.setdefault(pg, []).append(t)

    for page_data in pages:
        pg_num = page_data.get("page_number", 0)
        text   = page_data.get("text", "")

        if not text.strip():
            continue

        lines      = text.splitlines()
        paragraphs = _lines_to_paragraphs(lines)

        for para in paragraphs:
            ptype = para["type"]
            ptxt  = para["text"]
            plvl  = para.get("level", 0)

            if ptype == "heading":
                add_heading(ptxt, plvl or 1)
            elif ptype == "listitem":
                add_list_item(ptxt)
            else:
                add_paragraph_text(ptxt)

        # Insert tables detected on this page
        for tbl_data in tables_by_page.get(pg_num, []):
            html = tbl_data.get("html", "")
            rows = _html_table_to_rows(html)
            if rows:
                doc.add_paragraph()   # spacing
                add_table_from_rows(rows)
                doc.add_paragraph()

        # Page break between pages (except last)
        if pg_num < len(pages):
            doc.add_page_break()

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def convert_scanned_pdf_to_docx(
    pdf_bytes: bytes,
    extract_tables: bool = True,
    lang: str | None = None,
) -> dict:
    """
    Main entry point: convert scanned PDF bytes to DOCX bytes.

    Returns {docx_bytes, page_count, tables_found, ocr_used, language}.
    """
    from ocr.advanced_ocr import ocr_pdf_full

    ocr_result = ocr_pdf_full(
        pdf_bytes,
        extract_tables=extract_tables,
        lang=lang,
    )

    page_texts  = ocr_result.get("page_texts", [])
    tables      = ocr_result.get("tables", [])

    # Annotate pages with page numbers for table lookup
    pages = [
        {"text": txt, "page_number": i + 1}
        for i, txt in enumerate(page_texts)
    ]

    docx_bytes = build_docx_from_ocr(pages, tables)

    return {
        "docx_bytes":    docx_bytes,
        "page_count":    ocr_result["page_count"],
        "tables_found":  len(tables),
        "ocr_used":      not ocr_result["has_native_text"],
        "language":      ocr_result["language"],
    }
