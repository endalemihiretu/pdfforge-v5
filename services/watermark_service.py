"""
services/watermark_service.py
Watermark system — text and image watermarks with full control.

Features:
  - Text watermarks (font, size, color, opacity, rotation)
  - Image watermarks (resize, opacity, rotation)
  - Position presets (center, tile, corners, diagonal)
  - Batch watermarking
"""

import os
import fitz
from PIL import Image, ImageDraw, ImageFont
import io
import math
from utils.files import generate_id, get_output_path


# ─── TEXT WATERMARK ─────────────────────────────────────────────────────────

def add_text_watermark(
    input_path: str,
    text: str,
    options: dict = None
) -> str:
    """
    Add a text watermark to every page of a PDF.

    options:
      font_size   (int)   — default 48
      opacity     (float) — 0.0–1.0, default 0.3
      rotation    (int)   — degrees, default 45
      color       (str)   — hex '#RRGGBB', default '#888888'
      position    (str)   — 'center'|'tile'|'top-left'|'top-right'|'bottom-left'|'bottom-right'
      pages       (list)  — page numbers (1-indexed); None = all pages
    """
    opts       = options or {}
    font_size  = opts.get("font_size",  48)
    opacity    = float(opts.get("opacity",   0.3))
    rotation   = float(opts.get("rotation",  45))
    color_hex  = opts.get("color",     "#888888").lstrip("#")
    position   = opts.get("position",  "center")
    page_nums  = opts.get("pages",     None)

    # Parse color
    r = int(color_hex[0:2], 16) / 255
    g = int(color_hex[2:4], 16) / 255
    b = int(color_hex[4:6], 16) / 255

    doc = fitz.open(input_path)
    targets = _resolve_pages(page_nums, len(doc))

    for idx, page in enumerate(doc):
        if (idx + 1) not in targets:
            continue

        pw, ph = page.rect.width, page.rect.height

        if position == "tile":
            _tile_text(page, text, font_size, r, g, b, opacity, rotation, pw, ph)
        else:
            pos = _get_position(position, pw, ph)
            page.insert_text(
                pos,
                text,
                fontsize=font_size,
                color=(r, g, b),
                rotate=rotation,
                fill_opacity=opacity,
            )

    out = get_output_path(f"watermarked_{generate_id()}.pdf")
    doc.save(out, garbage=4, deflate=True)
    doc.close()
    return out


def _tile_text(page, text, font_size, r, g, b, opacity, rotation, pw, ph):
    """Tile the watermark text across the entire page."""
    step_x = max(150, len(text) * font_size * 0.5)
    step_y = font_size * 3
    x = -pw
    while x < pw * 2:
        y = -ph
        while y < ph * 2:
            page.insert_text(
                (x, y),
                text,
                fontsize=font_size,
                color=(r, g, b),
                rotate=rotation,
                fill_opacity=opacity,
            )
            y += step_y
        x += step_x


def _get_position(preset: str, pw: float, ph: float) -> tuple:
    margin = 50
    positions = {
        "center":       (pw / 2,        ph / 2),
        "top-left":     (margin,         margin + 20),
        "top-right":    (pw - margin,    margin + 20),
        "bottom-left":  (margin,         ph - margin),
        "bottom-right": (pw - margin,    ph - margin),
    }
    return positions.get(preset, (pw / 2, ph / 2))


# ─── IMAGE WATERMARK ────────────────────────────────────────────────────────

def add_image_watermark(
    input_path: str,
    image_bytes: bytes,
    options: dict = None
) -> str:
    """
    Add an image watermark to every page of a PDF.

    options:
      opacity   (float) — 0.0–1.0, default 0.3
      rotation  (float) — degrees, default 0
      scale     (float) — fraction of page width, default 0.3
      position  (str)   — preset, default 'center'
      pages     (list)  — 1-indexed page list; None = all
    """
    opts     = options or {}
    opacity  = float(opts.get("opacity",  0.3))
    rotation = float(opts.get("rotation", 0))
    scale    = float(opts.get("scale",    0.3))
    position = opts.get("position", "center")
    page_nums = opts.get("pages",   None)

    doc = fitz.open(input_path)
    targets = _resolve_pages(page_nums, len(doc))

    # Prepare watermark image with opacity
    wm_img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    if rotation:
        wm_img = wm_img.rotate(rotation, expand=True)

    for idx, page in enumerate(doc):
        if (idx + 1) not in targets:
            continue

        pw, ph = page.rect.width, page.rect.height
        wm_w = int(pw * scale)
        wm_h = int(wm_img.height * (wm_w / wm_img.width))
        wm_resized = wm_img.resize((wm_w, wm_h), Image.LANCZOS)

        # Apply opacity
        r2, g2, b2, a2 = wm_resized.split()
        a2 = a2.point(lambda p: int(p * opacity))
        wm_final = Image.merge("RGBA", (r2, g2, b2, a2))

        # Convert to bytes
        buf = io.BytesIO()
        wm_final.save(buf, format="PNG")
        buf.seek(0)
        wm_bytes = buf.read()

        # Position
        pos = _get_position(position, pw, ph)
        rect = fitz.Rect(
            pos[0] - wm_w / 2,
            pos[1] - wm_h / 2,
            pos[0] + wm_w / 2,
            pos[1] + wm_h / 2,
        )
        page.insert_image(rect, stream=wm_bytes)

    out = get_output_path(f"watermarked_{generate_id()}.pdf")
    doc.save(out, garbage=4, deflate=True)
    doc.close()
    return out


# ─── HELPERS ────────────────────────────────────────────────────────────────

def _resolve_pages(page_nums, total: int) -> set:
    if not page_nums:
        return set(range(1, total + 1))
    return {p for p in page_nums if 1 <= p <= total}
