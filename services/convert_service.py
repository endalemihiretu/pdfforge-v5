"""
services/convert_service.py
PDF → Word (DOCX) conversion pipeline:
  1. Extract text + tables with pdfplumber
  2. Detect if scanned → fallback to OCR (Tesseract)
  3. Reconstruct DOCX with python-docx
  4. Optional: AI-enhanced structure detection
"""

import os
import re
import pdfplumber
import pytesseract
from pypdf import PdfReader
from pdf2image import convert_from_path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH

from utils.files import generate_id, get_output_path

# Minimum characters per page to consider it "text-based" (not scanned)
MIN_CHARS_FOR_TEXT = 30


# ─── MAIN ENTRY POINT ─────────────────────────────────────────────────────────

def convert_pdf_to_word(input_path: str, options: dict = None) -> dict:
    """
    Convert a PDF to DOCX.

    options keys:
      use_ocr       (bool) - force OCR even on text PDFs
      detect_tables (bool) - extract tables into Word tables
      use_ai        (bool) - use AI to restructure (requires OPENAI_API_KEY)

    Returns:
      dict with output_path, pages, ocr_used, ai_used
    """
    opts          = options or {}
    force_ocr     = opts.get("use_ocr", False)
    detect_tables = opts.get("detect_tables", True)
    use_ai        = opts.get("use_ai", False)

    # Step 1: Analyse the PDF
    page_data = _extract_pages(input_path, detect_tables)
    total_pages = len(page_data)

    # Step 2: Decide if OCR is needed
    total_chars = sum(len(p["text"]) for p in page_data)
    needs_ocr   = force_ocr or (total_chars < MIN_CHARS_FOR_TEXT * total_pages)
    ocr_used    = False

    if needs_ocr:
        page_data = _ocr_pages(input_path, total_pages)
        ocr_used  = True

    # Step 3: Optional AI restructuring
    ai_used = False
    if use_ai and os.environ.get("OPENAI_API_KEY"):
        try:
            from services.ai_service import reconstruct_structure
            for page in page_data:
                page["text"] = reconstruct_structure(page["text"])
            ai_used = True
        except Exception as e:
            print(f"[convert] AI enhancement failed, continuing without it: {e}")

    # Step 4: Build the DOCX
    output_path = _build_docx(page_data, detect_tables)

    return {
        "output_path": output_path,
        "pages":       total_pages,
        "ocr_used":    ocr_used,
        "ai_used":     ai_used,
    }


# ─── EXTRACT TEXT + TABLES ────────────────────────────────────────────────────

def _extract_pages(input_path: str, detect_tables: bool) -> list[dict]:
    """
    Use pdfplumber to extract text and tables per page.
    Returns list of dicts: {text, tables}
    """
    pages = []

    with pdfplumber.open(input_path) as pdf:
        for page in pdf.pages:
            text   = page.extract_text() or ""
            tables = []

            if detect_tables:
                try:
                    raw_tables = page.extract_tables() or []
                    tables = [t for t in raw_tables if t]
                except Exception:
                    tables = []

            pages.append({"text": text.strip(), "tables": tables})

    return pages


# ─── OCR FALLBACK ─────────────────────────────────────────────────────────────

def _ocr_pages(input_path: str, total_pages: int) -> list[dict]:
    """
    Convert each page to image and run Tesseract OCR.
    Returns list of dicts: {text, tables}
    """
    print(f"[convert] Running OCR on {total_pages} page(s)...")

    try:
        images = convert_from_path(input_path, dpi=200)
    except Exception as e:
        raise RuntimeError(f"Could not render PDF pages for OCR: {e}")

    pages = []
    for img in images:
        try:
            text = pytesseract.image_to_string(img, config="--psm 6")
        except Exception as e:
            print(f"[ocr] Page OCR failed: {e}")
            text = ""
        pages.append({"text": text.strip(), "tables": []})

    return pages


# ─── BUILD DOCX ───────────────────────────────────────────────────────────────

def _build_docx(page_data: list[dict], include_tables: bool) -> str:
    """
    Construct a DOCX document from extracted page data.
    Returns path to saved .docx file.
    """
    doc = Document()

    # Set reasonable margins
    for section in doc.sections:
        section.top_margin    = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin   = Inches(1.2)
        section.right_margin  = Inches(1.2)

    for page_idx, page in enumerate(page_data):
        text   = page.get("text", "")
        tables = page.get("tables", [])

        # Write text paragraphs
        if text:
            for line in text.split("\n"):
                line = line.strip()
                if not line:
                    doc.add_paragraph("")
                    continue

                # Heuristic heading detection
                if _looks_like_heading(line):
                    doc.add_heading(line, level=_heading_level(line))
                elif line.startswith(("• ", "- ", "* ", "· ")):
                    p = doc.add_paragraph(line[2:], style="List Bullet")
                elif re.match(r"^\d+[\.\)]\s", line):
                    p = doc.add_paragraph(
                        re.sub(r"^\d+[\.\)]\s", "", line),
                        style="List Number"
                    )
                else:
                    doc.add_paragraph(line)

        # Write tables
        if include_tables and tables:
            for table_data in tables:
                _add_table(doc, table_data)
                doc.add_paragraph("")  # spacer after table

        # Page break between pages (except last)
        if page_idx < len(page_data) - 1:
            doc.add_page_break()

    output_path = get_output_path(f"converted_{generate_id()}.docx")
    doc.save(output_path)
    return output_path


def _add_table(doc: Document, table_data: list[list]):
    """Add a pdfplumber table into the Word document."""
    if not table_data or not table_data[0]:
        return

    rows = len(table_data)
    cols = max(len(row) for row in table_data)

    tbl = doc.add_table(rows=rows, cols=cols)
    tbl.style = "Table Grid"

    for r_idx, row in enumerate(table_data):
        for c_idx, cell_val in enumerate(row):
            if c_idx >= cols:
                break
            cell = tbl.cell(r_idx, c_idx)
            cell.text = str(cell_val or "").strip()

            # Bold first row (header)
            if r_idx == 0:
                for para in cell.paragraphs:
                    for run in para.runs:
                        run.bold = True


def _looks_like_heading(line: str) -> bool:
    """
    Heuristic: short line, mostly title-case or ALL CAPS,
    no trailing punctuation.
    """
    if len(line) > 80:
        return False
    if line.endswith((".", ",", ";", ":", "?")):
        return False
    words = line.split()
    if not words:
        return False
    # All caps heading
    if line.isupper() and len(words) <= 10:
        return True
    # Title Case heading
    title_case_count = sum(1 for w in words if w and w[0].isupper())
    return title_case_count / len(words) >= 0.7 and len(words) <= 12


def _heading_level(line: str) -> int:
    """Estimate heading level from text characteristics."""
    if line.isupper():
        return 1
    if len(line) <= 30:
        return 2
    return 3
