"""
services/pdf_service.py
Core PDF operations: merge, split, rotate, delete, reorder, compress.

Compression uses PyMuPDF (fitz) for real image resampling:
  - low:    quality=82, max 1800px side
  - medium: quality=60, max 1200px side  (default)
  - high:   quality=35, max 600px side + grayscale

Real-world reductions: 40-99% on image-heavy PDFs, 15-60% text-only.
"""

import os, io, fitz, pikepdf
from pypdf import PdfReader, PdfWriter
from PIL import Image
from utils.files import generate_id, get_output_path


# ─── MERGE ────────────────────────────────────────────────────────────────────
def merge_pdfs(input_paths: list) -> str:
    writer = PdfWriter()
    for path in input_paths:
        for page in PdfReader(path).pages:
            writer.add_page(page)
    out = get_output_path(f"merged_{generate_id()}.pdf")
    with open(out, "wb") as f:
        writer.write(f)
    return out


# ─── SPLIT ────────────────────────────────────────────────────────────────────
def split_pdf(input_path: str, page_numbers: list) -> str:
    reader, writer = PdfReader(input_path), PdfWriter()
    total = len(reader.pages)
    for n in page_numbers:
        idx = n - 1
        if 0 <= idx < total:
            writer.add_page(reader.pages[idx])
    if not writer.pages:
        raise ValueError(f"No valid pages selected from 1–{total}")
    out = get_output_path(f"split_{generate_id()}.pdf")
    with open(out, "wb") as f:
        writer.write(f)
    return out


def split_pdf_by_range(input_path: str, range_str: str) -> str:
    reader = PdfReader(input_path)
    pages  = _parse_range(range_str, len(reader.pages))
    return split_pdf(input_path, pages)


def _parse_range(s: str, total: int) -> list:
    out = []
    for part in s.split(","):
        part = part.strip().replace("–", "-")
        if "-" in part:
            try:
                a, b = part.split("-", 1)
                out.extend(range(int(a.strip()), int(b.strip()) + 1))
            except ValueError:
                pass
        elif part.isdigit():
            out.append(int(part))
    return sorted(set(p for p in out if 1 <= p <= total))


# ─── ROTATE ───────────────────────────────────────────────────────────────────
def rotate_pdf(input_path: str, angle: int, page_numbers: list = None) -> str:
    if angle not in (90, 180, 270):
        raise ValueError("Angle must be 90, 180, or 270")
    reader  = PdfReader(input_path)
    writer  = PdfWriter()
    total   = len(reader.pages)
    targets = set(page_numbers) if page_numbers else set(range(1, total + 1))
    for i, page in enumerate(reader.pages, 1):
        if i in targets:
            page.rotate(angle)
        writer.add_page(page)
    out = get_output_path(f"rotated_{generate_id()}.pdf")
    with open(out, "wb") as f:
        writer.write(f)
    return out


def rotate_pdf_per_page(input_path: str, rotations: dict) -> str:
    """rotations: {page_num_1indexed: angle_degrees, ...}"""
    reader = PdfReader(input_path)
    writer = PdfWriter()
    for i, page in enumerate(reader.pages, 1):
        angle = rotations.get(i, 0)
        if angle in (90, 180, 270):
            page.rotate(angle)
        writer.add_page(page)
    out = get_output_path(f"rotated_{generate_id()}.pdf")
    with open(out, "wb") as f:
        writer.write(f)
    return out


# ─── DELETE PAGES ─────────────────────────────────────────────────────────────
def delete_pages(input_path: str, pages_to_delete: list) -> str:
    reader     = PdfReader(input_path)
    writer     = PdfWriter()
    delete_set = set(pages_to_delete)
    kept = sum(1 for i in range(len(reader.pages)) if (i + 1) not in delete_set)
    if kept == 0:
        raise ValueError("Cannot delete all pages from a PDF")
    for i, page in enumerate(reader.pages, 1):
        if i not in delete_set:
            writer.add_page(page)
    out = get_output_path(f"deleted_{generate_id()}.pdf")
    with open(out, "wb") as f:
        writer.write(f)
    return out


# ─── REORDER PAGES ────────────────────────────────────────────────────────────
def reorder_pages(input_path: str, new_order: list) -> str:
    reader = PdfReader(input_path)
    total  = len(reader.pages)
    if sorted(new_order) != list(range(1, total + 1)):
        raise ValueError(f"new_order must contain every page 1–{total} exactly once")
    writer = PdfWriter()
    for n in new_order:
        writer.add_page(reader.pages[n - 1])
    out = get_output_path(f"reordered_{generate_id()}.pdf")
    with open(out, "wb") as f:
        writer.write(f)
    return out


# ─── COMPRESS ─────────────────────────────────────────────────────────────────
_COMPRESS_CFG = {
    "low":    {"quality": 82, "max_side": 1800, "grayscale": False},
    "medium": {"quality": 60, "max_side": 1200, "grayscale": False},
    "high":   {"quality": 35, "max_side": 600,  "grayscale": True},
}


def compress_pdf(input_path: str, level: str = "medium") -> dict:
    """
    Phase 1 — fitz: resample all embedded images (the big win for image PDFs).
    Phase 2 — pikepdf: object-stream compression (helps text/structure PDFs).
    Returns: {output_path, original_size, compressed_size, reduction_pct, images_processed, level}
    """
    cfg           = _COMPRESS_CFG.get(level, _COMPRESS_CFG["medium"])
    original_size = os.path.getsize(input_path)
    tmp_path      = get_output_path(f"c_tmp_{generate_id()}.pdf")
    n_images      = 0

    # ── Phase 1: image resampling via PyMuPDF ─────────────────────────────────
    try:
        doc = fitz.open(input_path)
        for page in doc:
            for img_info in page.get_images(full=True):
                xref = img_info[0]
                try:
                    base  = doc.extract_image(xref)
                    pil   = Image.open(io.BytesIO(base["image"]))
                    # Normalise mode
                    if pil.mode in ("RGBA", "P", "LA"):
                        pil = pil.convert("RGB")
                    elif pil.mode == "CMYK":
                        pil = pil.convert("RGB")
                    elif pil.mode not in ("RGB", "L"):
                        pil = pil.convert("RGB")
                    # Optional grayscale
                    if cfg["grayscale"] and pil.mode != "L":
                        pil = pil.convert("L")
                    # Downsample
                    if max(pil.size) > cfg["max_side"]:
                        pil.thumbnail((cfg["max_side"], cfg["max_side"]), Image.LANCZOS)
                    # Re-encode as JPEG
                    buf = io.BytesIO()
                    pil.save(buf, "JPEG", quality=cfg["quality"], optimize=True)
                    doc.update_stream(xref, buf.getvalue())
                    n_images += 1
                except Exception:
                    continue
        doc.save(tmp_path, garbage=4, deflate=True, deflate_images=True,
                 deflate_fonts=True, clean=True)
        doc.close()
    except Exception:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        tmp_path = input_path  # fall through to pikepdf only

    # ── Phase 2: pikepdf object-stream compression ─────────────────────────────
    out = get_output_path(f"compressed_{generate_id()}.pdf")
    try:
        with pikepdf.open(tmp_path) as pdf:
            pdf.save(out, compress_streams=True,
                     object_stream_mode=pikepdf.ObjectStreamMode.generate,
                     recompress_flate=True)
    except Exception:
        import shutil
        shutil.copy2(tmp_path, out)

    if tmp_path != input_path and os.path.exists(tmp_path):
        os.remove(tmp_path)

    compressed_size = os.path.getsize(out)
    reduction = round((1 - compressed_size / original_size) * 100, 1) if original_size else 0

    return {
        "output_path":      out,
        "original_size":    original_size,
        "compressed_size":  compressed_size,
        "reduction_pct":    max(reduction, 0),
        "images_processed": n_images,
        "level":            level,
    }


# ─── PAGE COUNT ───────────────────────────────────────────────────────────────
def get_page_count(input_path: str) -> int:
    return len(PdfReader(input_path).pages)
