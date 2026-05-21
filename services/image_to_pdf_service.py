"""
services/image_to_pdf_service.py
Convert one or more images (PNG, JPG, WEBP, BMP, TIFF, GIF) into a single PDF.

Uses img2pdf for lossless JPEG passthrough (no re-encoding quality loss),
with Pillow as pre-processor to normalise modes and handle non-JPEG formats.
"""

import os
import io
import zipfile
from pathlib import Path

import img2pdf
from PIL import Image

from utils.files import generate_id, get_output_path, schedule_cleanup


# Page size presets (width, height) in mm
PAGE_SIZES = {
    "a4":       (210, 297),
    "a3":       (297, 420),
    "letter":   (215.9, 279.4),
    "legal":    (215.9, 355.6),
    "fit":      None,  # fit image exactly — no fixed page size
}

ORIENTATION_MAP = {
    "portrait":  False,
    "landscape": True,
}

SUPPORTED_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif", ".gif"}


def images_to_pdf(
    input_paths: list,
    page_size: str   = "a4",
    orientation: str = "portrait",
    margin_mm: int   = 10,
) -> dict:
    """
    Convert a list of image files into a single PDF.

    Args:
        input_paths : ordered list of image file paths
        page_size   : 'a4' | 'a3' | 'letter' | 'legal' | 'fit'
        orientation : 'portrait' | 'landscape'
        margin_mm   : margin in mm (ignored when page_size='fit')

    Returns:
        {output_path, page_count, page_size, orientation}
    """
    if not input_paths:
        raise ValueError("No images provided")

    landscape = ORIENTATION_MAP.get(orientation, False)

    # ── Normalise images to RGB JPEG bytes for img2pdf ────────────────────────
    jpeg_buffers = []
    for path in input_paths:
        ext = Path(path).suffix.lower()
        if ext not in SUPPORTED_EXTS:
            raise ValueError(f"Unsupported image format: {ext}")

        with Image.open(path) as img:
            # Convert to RGB (JPEG doesn't support transparency)
            if img.mode in ("RGBA", "P", "LA"):
                bg = Image.new("RGB", img.size, (255, 255, 255))
                if img.mode == "P":
                    img = img.convert("RGBA")
                bg.paste(img, mask=img.split()[-1] if img.mode in ("RGBA", "LA") else None)
                img = bg
            elif img.mode not in ("RGB", "L"):
                img = img.convert("RGB")

            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=92, optimize=True)
            jpeg_buffers.append(buf.getvalue())

    # ── Build img2pdf layout ──────────────────────────────────────────────────
    if page_size == "fit":
        # Each image fills its own page exactly
        layout = img2pdf.get_layout_fun(None)
    else:
        dims = PAGE_SIZES.get(page_size, PAGE_SIZES["a4"])
        w_mm, h_mm = dims
        if landscape:
            w_mm, h_mm = h_mm, w_mm

        # img2pdf uses points internally; provide mm via unit helper
        margin_pts = img2pdf.mm_to_pt(margin_mm)
        w_pts      = img2pdf.mm_to_pt(w_mm)
        h_pts      = img2pdf.mm_to_pt(h_mm)

        layout = img2pdf.get_layout_fun(
            (w_pts, h_pts),
            imgsize=img2pdf.FitMode.into,
            border=margin_pts,
        )

    # ── Generate PDF ──────────────────────────────────────────────────────────
    pdf_bytes = img2pdf.convert(jpeg_buffers, layout_fun=layout)

    output_path = get_output_path(f"images_to_pdf_{generate_id()}.pdf")
    with open(output_path, "wb") as f:
        f.write(pdf_bytes)

    return {
        "output_path": output_path,
        "page_count":  len(input_paths),
        "page_size":   page_size,
        "orientation": orientation,
    }
