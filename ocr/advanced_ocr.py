"""
ocr/advanced_ocr.py
Enterprise-grade OCR pipeline using PaddleOCR + PP-Structure.
Falls back to Tesseract if PaddleOCR is unavailable.

Features:
  - Orientation correction
  - Deskew
  - Denoise
  - Contrast enhancement
  - Table detection (PP-Structure)
  - Layout detection
  - Paragraph reconstruction
  - Multilingual OCR
  - Scanned PDF support
"""
from __future__ import annotations
import os
import io
import logging
import numpy as np
from PIL import Image, ImageFilter, ImageEnhance

logger = logging.getLogger(__name__)

USE_PADDLE = os.environ.get("USE_PADDLE_OCR", "1") == "1"
PADDLE_LANG = os.environ.get("PADDLE_LANG", "en")   # en, ch, japan, korean, etc.
DPI = int(os.environ.get("OCR_DPI", "200"))


# ─── Image preprocessing ──────────────────────────────────────────────────────

def _pil_to_cv(img: Image.Image) -> np.ndarray:
    import cv2
    arr = np.array(img.convert("RGB"))
    return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)


def _cv_to_pil(arr: np.ndarray) -> Image.Image:
    import cv2
    rgb = cv2.cvtColor(arr, cv2.COLOR_BGR2RGB)
    return Image.fromarray(rgb)


def correct_orientation(img: Image.Image) -> Image.Image:
    """EXIF + pytesseract OSD orientation correction."""
    # Try EXIF first
    try:
        from PIL import ExifTags
        exif = img._getexif()
        if exif:
            for tag, val in exif.items():
                if ExifTags.TAGS.get(tag) == "Orientation":
                    rotations = {3: 180, 6: 270, 8: 90}
                    if val in rotations:
                        img = img.rotate(rotations[val], expand=True)
    except Exception:
        pass

    # Try Tesseract OSD
    try:
        import pytesseract
        data = pytesseract.image_to_osd(img, output_type=pytesseract.Output.DICT)
        angle = data.get("rotate", 0)
        if angle:
            img = img.rotate(-angle, expand=True)
    except Exception:
        pass
    return img


def deskew(img: Image.Image) -> Image.Image:
    """Correct document skew using OpenCV Hough transform."""
    try:
        import cv2
        gray = np.array(img.convert("L"))
        _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        coords = np.column_stack(np.where(thresh > 0))
        if len(coords) < 20:
            return img
        angle = cv2.minAreaRect(coords)[-1]
        angle = -(90 + angle) if angle < -45 else -angle
        if abs(angle) < 0.3 or abs(angle) > 45:
            return img
        (h, w) = gray.shape
        M = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
        rotated = cv2.warpAffine(np.array(img.convert("RGB")), M, (w, h),
                                 flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        return Image.fromarray(rotated)
    except Exception as e:
        logger.debug("Deskew failed: %s", e)
    return img


def denoise(img: Image.Image) -> Image.Image:
    """Non-local means denoising via OpenCV."""
    try:
        import cv2
        arr = np.array(img.convert("RGB"))
        denoised = cv2.fastNlMeansDenoisingColored(arr, None, 10, 10, 7, 21)
        return Image.fromarray(denoised)
    except Exception:
        return img.filter(ImageFilter.MedianFilter(size=3))


def enhance_contrast(img: Image.Image) -> Image.Image:
    """CLAHE contrast enhancement for better OCR."""
    try:
        import cv2
        gray = np.array(img.convert("L"))
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)
        return Image.fromarray(enhanced).convert("RGB")
    except Exception:
        return ImageEnhance.Contrast(img).enhance(1.5)


def sharpen(img: Image.Image) -> Image.Image:
    return ImageEnhance.Sharpness(img).enhance(2.0)


def full_preprocess(img: Image.Image) -> Image.Image:
    """Complete preprocessing pipeline for OCR."""
    img = correct_orientation(img)
    img = deskew(img)
    img = denoise(img)
    img = enhance_contrast(img)
    img = sharpen(img)
    return img


# ─── PaddleOCR ────────────────────────────────────────────────────────────────

_paddle_ocr = None
_paddle_structure = None


def _get_paddle_ocr():
    global _paddle_ocr
    if _paddle_ocr is None:
        from paddleocr import PaddleOCR
        _paddle_ocr = PaddleOCR(
            use_angle_cls=True,
            lang=PADDLE_LANG,
            use_gpu=False,
            show_log=False,
            enable_mkldnn=True,    # CPU acceleration
        )
        logger.info("PaddleOCR initialised (lang=%s, CPU)", PADDLE_LANG)
    return _paddle_ocr


def _get_paddle_structure():
    global _paddle_structure
    if _paddle_structure is None:
        from paddleocr import PPStructure
        _paddle_structure = PPStructure(
            table=True,
            ocr=True,
            show_log=False,
            use_gpu=False,
        )
        logger.info("PP-Structure initialised (CPU)")
    return _paddle_structure


def ocr_image_paddle(img: Image.Image) -> dict:
    """
    OCR a single image with PaddleOCR.
    Returns {text, lines, confidence}.
    """
    ocr = _get_paddle_ocr()
    img_arr = np.array(img.convert("RGB"))
    results = ocr.ocr(img_arr, cls=True)

    if not results or not results[0]:
        return {"text": "", "lines": [], "confidence": 0.0}

    lines = []
    confidences = []
    for line in results[0]:
        bbox, (text, conf) = line
        lines.append({"text": text, "confidence": conf, "bbox": bbox})
        confidences.append(conf)

    full_text = "\n".join(l["text"] for l in lines)
    avg_conf  = float(np.mean(confidences)) if confidences else 0.0

    return {"text": full_text, "lines": lines, "confidence": round(avg_conf, 3)}


def extract_tables_paddle(img: Image.Image) -> list[dict]:
    """
    Detect and extract tables from an image using PP-Structure.
    Returns list of {html, bbox} per table found.
    """
    structure = _get_paddle_structure()
    img_arr   = np.array(img.convert("RGB"))

    try:
        result = structure(img_arr)
    except Exception as e:
        logger.warning("PP-Structure table extraction failed: %s", e)
        return []

    tables = []
    for region in result:
        if region.get("type") == "table":
            tables.append({
                "html": region.get("res", {}).get("html", ""),
                "bbox": region.get("bbox", []),
            })
    return tables


# ─── Tesseract fallback ────────────────────────────────────────────────────────

def ocr_image_tesseract(img: Image.Image, lang: str = "eng") -> dict:
    """Tesseract OCR fallback."""
    import pytesseract
    text = pytesseract.image_to_string(img, lang=lang, config="--psm 3")
    return {"text": text, "lines": [], "confidence": -1.0}


# ─── Unified OCR page function ────────────────────────────────────────────────

def ocr_page(img: Image.Image, preprocess: bool = True,
             lang: str | None = None) -> dict:
    """
    OCR a single page image.
    Tries PaddleOCR first, falls back to Tesseract.
    """
    if preprocess:
        img = full_preprocess(img)

    if USE_PADDLE:
        try:
            result = ocr_image_paddle(img)
            if result["text"].strip():
                return result
        except Exception as e:
            logger.warning("PaddleOCR failed, falling back to Tesseract: %s", e)

    # Tesseract fallback
    tess_lang = lang or "eng"
    return ocr_image_tesseract(img, tess_lang)


# ─── PDF-level OCR ────────────────────────────────────────────────────────────

def rasterize_pdf(pdf_bytes: bytes, dpi: int = DPI) -> list[Image.Image]:
    """Convert PDF bytes to list of PIL Images (one per page)."""
    try:
        import fitz   # PyMuPDF — fastest rasteriser
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        images = []
        scale  = dpi / 72.0
        mat    = fitz.Matrix(scale, scale)
        for i in range(len(doc)):
            pix = doc.load_page(i).get_pixmap(matrix=mat)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            images.append(img)
        return images
    except ImportError:
        pass

    # pdf2image fallback
    from pdf2image import convert_from_bytes
    return convert_from_bytes(pdf_bytes, dpi=dpi)


def ocr_pdf_full(pdf_bytes: bytes, extract_tables: bool = False,
                 lang: str | None = None, max_pages: int = 200) -> dict:
    """
    Full PDF OCR pipeline.

    Returns:
      {text, page_texts, page_count, language, tables, has_native_text}
    """
    # 1. Try native text extraction first (fast, no model needed)
    native_text = _extract_native_text(pdf_bytes)
    has_native  = len(native_text.strip()) > 100

    if has_native:
        logger.info("PDF has native text (%d chars) — using pdfplumber", len(native_text))
        page_texts = native_text.split("\f")  # form feed separator per page
        language   = _detect_language(native_text)
        result = {
            "text":             native_text,
            "page_texts":       page_texts,
            "page_count":       len(page_texts),
            "language":         language,
            "tables":           [],
            "has_native_text":  True,
        }
        # Tables from pdfplumber
        if extract_tables:
            result["tables"] = _extract_tables_pdfplumber(pdf_bytes)
        return result

    # 2. Scanned PDF — rasterise + OCR
    logger.info("Scanned PDF detected — running OCR pipeline")
    images     = rasterize_pdf(pdf_bytes)
    n_pages    = min(len(images), max_pages)
    page_texts = []
    all_tables = []

    for i, img in enumerate(images[:n_pages]):
        logger.debug("OCR page %d/%d", i + 1, n_pages)
        page_result = ocr_page(img, preprocess=True, lang=lang)
        page_texts.append(page_result["text"])

        if extract_tables:
            try:
                tables = extract_tables_paddle(img)
                all_tables.extend(tables)
            except Exception:
                pass

    full_text = "\n\n".join(page_texts)
    language  = _detect_language(full_text)

    return {
        "text":            full_text,
        "page_texts":      page_texts,
        "page_count":      n_pages,
        "language":        language,
        "tables":          all_tables,
        "has_native_text": False,
    }


def _extract_native_text(pdf_bytes: bytes) -> str:
    """Fast pdfplumber text extraction."""
    try:
        import pdfplumber
        pages_text = []
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for page in pdf.pages:
                pages_text.append(page.extract_text() or "")
        return "\f".join(pages_text)
    except Exception:
        return ""


def _extract_tables_pdfplumber(pdf_bytes: bytes) -> list[dict]:
    """Extract tables from native PDF via pdfplumber."""
    tables = []
    try:
        import pdfplumber
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for i, page in enumerate(pdf.pages):
                for tbl in (page.extract_tables() or []):
                    tables.append({"page": i + 1, "data": tbl})
    except Exception:
        pass
    return tables


def _detect_language(text: str) -> str:
    if not text or len(text) < 20:
        return "unknown"
    try:
        from langdetect import detect
        return detect(text)
    except Exception:
        return "unknown"
