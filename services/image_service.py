"""
services/image_service.py
PDF → Images conversion using pdf2image (pdftoppm wrapper).
Supports PNG, JPG, WebP output with configurable DPI.
"""

import os
import zipfile
from pdf2image import convert_from_path
from PIL import Image

from utils.files import generate_id, get_output_path, schedule_cleanup


def pdf_to_images(
    input_path: str,
    fmt:        str = "png",
    dpi:        int = 150,
) -> dict:
    """
    Convert each page of a PDF to an image file.

    Args:
        input_path : path to source PDF
        fmt        : 'png', 'jpg', or 'webp'
        dpi        : resolution (72, 150, or 300)

    Returns:
        dict with zip_path, page_count, format, dpi
    """
    fmt = fmt.lower()
    if fmt not in ("png", "jpg", "jpeg", "webp"):
        fmt = "png"
    if fmt == "jpeg":
        fmt = "jpg"

    dpi = int(dpi)
    if dpi not in (72, 150, 300):
        dpi = 150

    # pdf2image uses 'jpeg' internally
    pil_format = "JPEG" if fmt == "jpg" else fmt.upper()

    # Convert pages → PIL images
    images = convert_from_path(input_path, dpi=dpi)

    if not images:
        raise ValueError("Could not extract any pages from the PDF")

    # Save individual images to temp dir
    image_paths = []
    uid = generate_id()

    for i, img in enumerate(images, start=1):
        img_filename = f"page_{i:03d}.{fmt}"
        img_path = get_output_path(f"{uid}_{img_filename}")

        save_kwargs = {}
        if pil_format == "JPEG":
            save_kwargs["quality"] = 92
            img = img.convert("RGB")          # drop alpha for JPEG
        elif pil_format == "WEBP":
            save_kwargs["quality"] = 85

        img.save(img_path, format=pil_format, **save_kwargs)
        image_paths.append((img_filename, img_path))

    # Bundle into a ZIP
    zip_path = get_output_path(f"images_{uid}.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for arcname, img_path in image_paths:
            zf.write(img_path, arcname)

    # Schedule deletion of individual images (ZIP is cleaned up separately)
    schedule_cleanup([p for _, p in image_paths], delay_seconds=120)

    return {
        "zip_path":   zip_path,
        "page_count": len(images),
        "format":     fmt,
        "dpi":        dpi,
    }
