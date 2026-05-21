# PDFforge v5.0 — Enterprise Upgrade Changelog

## Summary

Complete transformation of PDF Forge into a full enterprise-grade AI PDF SaaS platform. All existing features are preserved and untouched. This update adds 8 new backend services, 4 new route modules, 12 new API endpoints, and a completely redesigned dark-mode premium frontend.

---

## New Backend Services

### services/watermark_service.py — NEW
- `add_text_watermark()` — text watermarks with font size, color, opacity, rotation, and 6 position presets
- `add_image_watermark()` — image watermarks with scale, opacity, rotation, position presets
- Tile mode: repeating watermark across entire page
- Per-page targeting via `pages` option
- PyMuPDF-based, no quality loss to non-watermarked content

### services/security_service.py — NEW
- `protect_pdf()` — AES-256 encryption (pikepdf R=6) with user + owner password
- `unlock_pdf()` — strip password protection, tries provided password then empty string
- `set_permissions()` — apply permission flags without open password
- `check_encryption()` — inspect PDF encryption status
- Permission flags: print (lowres+highres), copy, edit, annotations, forms

### services/redaction_service.py — NEW
- `redact_text()` — search-and-redact with case sensitivity option, PyMuPDF `apply_redactions()` for permanent removal (not overlay)
- `redact_areas()` — redact rectangular page regions by PDF-point coordinates
- Metadata stripping: clears title, author, subject, keywords, creator, producer, dates
- Black or white fill color support

### services/document_utilities_service.py — NEW
- `add_page_numbers()` — 6 position presets, custom color, font size, start number, prefix/suffix
- `crop_pdf()` — set PDF cropbox in points or percentages, per-page targeting
- `repair_pdf()` — PyMuPDF repair flag, clean + garbage-collect, returns warnings list
- `compare_pdfs()` — page-by-page text diff with similarity ratio, added/removed line stats, SequenceMatcher opcodes

---

## New Route Modules

### routes/security.py — NEW
- `POST /api/protect-pdf` — password-protect with AES-256 and permission flags
- `POST /api/unlock-pdf` — remove password from encrypted PDF
- `POST /api/check-pdf-security` — inspect encryption metadata

### routes/watermark.py — NEW
- `POST /api/watermark-pdf` — text or image watermark with all options via form fields

### routes/redact.py — NEW
- `POST /api/redact-pdf` — text search redaction or area redaction (mode=text|areas)

### routes/utilities.py — NEW
- `POST /api/add-page-numbers` — stamp page numbers with position, font, start number
- `POST /api/crop-pdf` — crop pages to custom box
- `POST /api/repair-pdf` — repair corrupt PDF, returns page count and warnings
- `POST /api/compare-pdf` — text diff of two PDFs, returns per-page similarity and change list

---

## server.py — Updated
- Registered 4 new blueprints: `security_bp`, `watermark_bp`, `redact_bp`, `utilities_bp`
- All existing blueprints untouched

---

## Frontend — Complete Redesign (index.html)

### Visual Identity
- Dark-mode first design (`#0a0a0f` base, layered surface system)
- Typography: Syne (headings, bold geometric) + DM Sans (body) + JetBrains Mono (data)
- Color system: accent violet `#6c63ff`, green, amber, red, teal, pink — all CSS variables
- Gradient hero with grid overlay, radial glow, animated status dot
- Gradient text on hero headline

### New Components
- **Category strip** — sticky below nav, filters tools by: All / Organize PDF / Convert PDF / Security / AI Tools
- **WatermarkOpts** — type toggle (text/image), live opacity slider, color picker, rotation select, position select
- **ProtectOpts** — dual password inputs, 3 permission toggles with animated toggle UI
- **RedactOpts** — term input with chip display, remove-per-chip, fill color select
- **ComparePdfs** — dual drop zone for file A/B, diff result with similarity %, per-page change cards
- **ImagesToPdf** — image grid uploader with live thumbnail preview and remove button
- **AISummarizer** — mode selector (short/bullet/executive), handles coming-soon gracefully
- **AIChat** — full message thread with typing indicator dots, enter-to-send
- **AIExtract** — one-click field extraction with JSON result display

### Tool Count
Previously: 9 tools
Now: **21 tools** across 4 categories

New tools added to frontend:
- Page Numbers, Crop PDF, Repair PDF, Compare PDFs (Organize)
- Protect PDF, Unlock PDF, Watermark PDF, Redact PDF (Security)
- AI Summarizer, Chat with PDF, Data Extraction, Smart OCR (AI)

### Existing Visual Editors — Preserved Exactly
- VisualDelete (click-to-select with DELETE badge)
- VisualReorder (drag-to-reorder with ghost state)
- VisualSplit (click-to-select with checkmark)
- VisualRotate (hover controls ↺ ⊘ ↻ with live rotation preview)
- Skeletons loading state
- useThumbs hook

### UX Improvements
- Progress bar with real-time % display during processing
- Result screen shows metadata chips (pages, compression %, repair warnings)
- Coming-soon handled gracefully — no broken state, shows 🚀 message
- Per-tool validation before submit (password required, redact terms required)
- Toast notification system preserved with improved styling
- Responsive breakpoints: 900px (tablet), 600px (mobile)

---

## Architecture Notes

### What was NOT changed
- All existing routes (merge, split, compress, rotate, delete, reorder, thumbnails, analytics, seo_pages, legal, image_to_pdf, convert, images, ai)
- All existing services (pdf_service, convert_service, document_service, image_service, ai_service, storage_service, storage_service_v2, image_to_pdf_service)
- models/__init__.py, extensions.py, middleware/, queues/, ocr/, utils/, config/
- docker-compose.yml, Dockerfile, nginx.conf, render.yaml, requirements.txt, .env.example
- Procfile, README.md

### New files added (8 total)
```
services/watermark_service.py
services/security_service.py
services/redaction_service.py
services/document_utilities_service.py
routes/security.py
routes/watermark.py
routes/redact.py
routes/utilities.py
```

### Modified files (2 total)
```
server.py        — +4 blueprint imports and registrations
index.html       — complete frontend redesign (backup: index_v4_backup.html)
```

---

## Upgrade Path

No database migrations required. No environment variable changes required. Install no additional pip packages (all new services use PyMuPDF + pikepdf already in requirements.txt).

To deploy:
```bash
# Existing Docker / Render / Railway setup works unchanged
docker-compose up --build
# or
gunicorn server:app
```
