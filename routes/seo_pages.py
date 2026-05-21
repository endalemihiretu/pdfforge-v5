"""
routes/seo_pages.py
Dedicated SEO landing pages for each tool.

Registers clean URLs:  /merge-pdf, /split-pdf, /compress-pdf, etc.
Each page:
  - Unique <title> and <meta description>
  - Structured FAQ schema (JSON-LD)
  - SoftwareApplication schema
  - Canonical URL
  - OpenGraph / Twitter card
  - H1/H2 content with keyword-rich copy
  - Internal links to related tools
  - Redirects user into the SPA with tool pre-selected

All HTML is rendered from a single Jinja2 template via a tiny data dict —
no duplication, easy to extend.
"""

import json
from flask import Blueprint, render_template_string, redirect, url_for

bp = Blueprint("seo_pages", __name__)

# ─── Tool page definitions ────────────────────────────────────────────────────

TOOL_PAGES = {
    "merge-pdf": {
        "title":       "Merge PDF Files Online Free — Combine Multiple PDFs Instantly",
        "description": "Merge multiple PDF files into one document online for free. No signup required. Fast, secure cloud processing — combine up to 20 PDFs in seconds.",
        "h1":          "Merge PDF Files Online",
        "h2":          "Combine Multiple PDFs Into One Document — Free & Instant",
        "tool_id":     "merge",
        "intro":       "Merging PDF files has never been easier. Upload multiple PDF documents, arrange them in your preferred order, and download a single combined PDF — all in seconds, with no account required.",
        "benefits":    [
            "Combine up to 20 PDF files in one operation",
            "Drag to reorder files before merging",
            "Preserves original quality and formatting",
            "Works with all PDF versions (1.0–2.0)",
            "Files automatically deleted after download",
        ],
        "use_cases":   "Merge PDF online for contracts, reports, invoices, presentations, research papers, and more.",
        "faqs": [
            {"q": "How do I merge PDF files online?",        "a": "Upload your PDF files to PDFforge, arrange them in the order you want, then click Merge. Your combined PDF downloads instantly."},
            {"q": "Is there a limit on how many PDFs I can merge?", "a": "You can merge up to 20 PDF files in one operation. Each file can be up to 50 MB."},
            {"q": "Does merging PDFs reduce quality?",        "a": "No. PDFforge preserves the original quality, fonts, images, and formatting of all merged documents."},
            {"q": "Are my files stored after merging?",       "a": "No. All uploaded files and the merged result are permanently deleted from our servers immediately after you download."},
        ],
        "related":     ["split-pdf", "compress-pdf", "reorder-pages"],
    },
    "split-pdf": {
        "title":       "Split PDF Online Free — Extract Pages from PDF Instantly",
        "description": "Split a PDF file online for free. Extract specific pages, page ranges, or individual pages. No signup. Fast and secure cloud processing.",
        "h1":          "Split PDF Online",
        "h2":          "Extract Pages or Ranges from Any PDF — Free & Instant",
        "tool_id":     "split",
        "intro":       "Extract exactly the pages you need from any PDF. Specify individual pages, ranges, or combinations — PDFforge splits your document precisely and delivers a clean PDF download.",
        "benefits":    [
            "Extract individual pages or page ranges",
            "Supports complex ranges like 1-3, 5, 7-9",
            "Original document quality preserved",
            "Instant cloud processing",
            "No watermarks added",
        ],
        "use_cases":   "Split PDF documents to share specific chapters, extract invoices, isolate sections of a report, or separate signed pages.",
        "faqs": [
            {"q": "How do I split a PDF into individual pages?", "a": "Upload your PDF, enter the pages or ranges you want to extract (e.g. 1-3, 5, 7-9), and click Split. Download your extracted PDF instantly."},
            {"q": "Can I extract multiple page ranges at once?",  "a": "Yes. Enter a comma-separated list of pages and ranges, for example: 1-3, 5, 8-10."},
            {"q": "Will the split PDF have watermarks?",          "a": "Never. PDFforge does not add watermarks or branding to any processed document."},
            {"q": "Is my original PDF safe?",                     "a": "Yes. Your original file is not modified. Splitting creates a new file, and both are deleted after download."},
        ],
        "related":     ["merge-pdf", "delete-pages", "compress-pdf"],
    },
    "compress-pdf": {
        "title":       "Compress PDF Online Free — Reduce PDF File Size Instantly",
        "description": "Compress PDF files online for free. Reduce file size by up to 80% while keeping quality. No signup required. Fast, secure cloud processing.",
        "h1":          "Compress PDF Online",
        "h2":          "Reduce PDF File Size Without Losing Quality — Free & Instant",
        "tool_id":     "compress",
        "intro":       "Large PDF files can be slow to email, upload, or share. PDFforge compresses your PDF using intelligent algorithms that dramatically reduce file size while preserving the visual quality of your document.",
        "benefits":    [
            "Reduce file size by up to 80%",
            "Three compression levels: low, medium, high",
            "Maintains fonts, images and formatting",
            "Ideal for email attachments and web upload",
            "No quality slider guesswork — smart presets",
        ],
        "use_cases":   "Compress PDF files for email, web forms, cloud storage, presentations, and document archives.",
        "faqs": [
            {"q": "How much can PDFforge compress a PDF?",        "a": "Results vary by content, but most PDFs are reduced by 40–80%. Image-heavy documents see the largest reductions."},
            {"q": "Will compression affect my PDF's readability?", "a": "At Medium and Low settings, visual quality is preserved. High compression may slightly reduce image sharpness while dramatically cutting file size."},
            {"q": "How do I choose the right compression level?",  "a": "Medium is recommended for most use cases. Use Low to prioritize quality, or High for maximum size reduction when sharing digitally."},
            {"q": "Does compressing a PDF damage the content?",    "a": "No. Text, fonts, and document structure are fully preserved. Only image data is optimized."},
        ],
        "related":     ["merge-pdf", "split-pdf", "pdf-to-word"],
    },
    "delete-pages": {
        "title":       "Delete Pages from PDF Online Free — Visual Page Removal",
        "description": "Delete pages from a PDF online for free. Visual thumbnail editor — click to select pages and remove them instantly. No signup required.",
        "h1":          "Delete Pages from PDF Online",
        "h2":          "Visually Select and Remove Pages from Any PDF — Free",
        "tool_id":     "delete",
        "intro":       "Remove unwanted pages from any PDF with PDFforge's visual page editor. Every page is rendered as a thumbnail so you can see exactly what you're deleting. Select multiple pages and remove them in one click.",
        "benefits":    [
            "Visual thumbnail preview of every page",
            "Click to select, click again to deselect",
            "Select multiple pages at once",
            "See exactly what you're removing before confirming",
            "No manual page number entry required",
        ],
        "use_cases":   "Delete blank pages, remove confidential sections, strip cover pages, or cut unwanted appendices from any PDF document.",
        "faqs": [
            {"q": "How do I delete pages from a PDF?",          "a": "Upload your PDF — every page appears as a visual thumbnail. Click to select the pages you want to delete, then click 'Delete Selected Pages'."},
            {"q": "Can I delete multiple pages at once?",        "a": "Yes. Click each page thumbnail to select it, or use 'Select All' and deselect the pages you want to keep."},
            {"q": "Can I undo a page deletion?",                 "a": "Not after processing, but you can immediately re-upload your original and try again. We recommend keeping your original file before deleting pages."},
            {"q": "What happens if I accidentally delete all pages?", "a": "PDFforge prevents this. You must keep at least one page — it will warn you if you try to delete every page."},
        ],
        "related":     ["reorder-pages", "split-pdf", "merge-pdf"],
    },
    "reorder-pages": {
        "title":       "Reorder PDF Pages Online Free — Drag and Drop Page Editor",
        "description": "Reorder pages in a PDF online for free. Visual drag-and-drop editor — rearrange pages by dragging thumbnails. No signup required.",
        "h1":          "Reorder PDF Pages Online",
        "h2":          "Drag and Drop to Rearrange Pages in Any PDF — Free & Visual",
        "tool_id":     "reorder",
        "intro":       "Rearrange the pages of any PDF with PDFforge's intuitive drag-and-drop editor. Every page is shown as a visual thumbnail — simply drag pages into your desired order and apply the new sequence.",
        "benefits":    [
            "Drag-and-drop visual page reordering",
            "See live thumbnails of every page",
            "Instant visual feedback as you drag",
            "Works on desktop and mobile (touch support)",
            "Preserves all document content and quality",
        ],
        "use_cases":   "Reorder PDF pages for presentations, reports, books, manuals, and any document where page sequence matters.",
        "faqs": [
            {"q": "How do I reorder pages in a PDF?",           "a": "Upload your PDF — every page appears as a draggable thumbnail card. Drag and drop pages into your desired order, then click 'Apply New Page Order'."},
            {"q": "Can I reorder pages on a mobile device?",    "a": "Yes. The visual editor supports touch drag-and-drop on mobile devices and tablets."},
            {"q": "Does reordering affect document quality?",   "a": "No. Page content, images, fonts, and formatting are all preserved exactly when pages are reordered."},
            {"q": "Can I move a page to any position?",         "a": "Yes — drag any page to any position in the document. There are no restrictions on the new order."},
        ],
        "related":     ["delete-pages", "merge-pdf", "split-pdf"],
    },
    "pdf-to-word": {
        "title":       "PDF to Word Converter Online Free — Convert PDF to DOCX",
        "description": "Convert PDF to Word (DOCX) online for free. Editable Word documents from any PDF. No signup required. Fast, accurate cloud conversion.",
        "h1":          "Convert PDF to Word Online",
        "h2":          "Turn Any PDF into an Editable Word Document — Free & Fast",
        "tool_id":     "pdf-to-word",
        "intro":       "Convert any PDF document into a fully editable Microsoft Word (.docx) file with PDFforge. Our cloud conversion engine accurately extracts text, preserves formatting, and delivers a clean Word document ready for editing.",
        "benefits":    [
            "Accurate text extraction and formatting",
            "Outputs standard .docx (Word) format",
            "Works with text-based and scanned PDFs",
            "No Microsoft Word installation required",
            "Instant download after conversion",
        ],
        "use_cases":   "Convert contracts, reports, invoices, research papers, and any PDF document into editable Word files.",
        "faqs": [
            {"q": "How do I convert a PDF to Word?",            "a": "Upload your PDF to PDFforge and click Convert. Your editable Word document (.docx) downloads automatically."},
            {"q": "Will the Word document look like the PDF?",  "a": "Yes, for standard text-based PDFs. Complex layouts with multiple columns may require minor formatting adjustments."},
            {"q": "Can I convert a scanned PDF to Word?",       "a": "Yes, for scanned PDFs basic OCR is applied. For best results with scanned documents, use our Smart OCR tool (coming soon)."},
            {"q": "Is the converted file editable in Google Docs?", "a": "Yes. The output .docx format is compatible with Microsoft Word, Google Docs, LibreOffice, and all modern word processors."},
        ],
        "related":     ["compress-pdf", "merge-pdf", "split-pdf"],
    },
    "ocr-pdf": {
        "title":       "OCR PDF Online Free — Convert Scanned PDF to Searchable Text",
        "description": "OCR PDF online: convert scanned documents into searchable, selectable text. Smart OCR with table detection. Coming soon to PDFforge.",
        "h1":          "OCR PDF Online — Smart Text Recognition",
        "h2":          "Convert Scanned PDFs to Searchable, Editable Documents",
        "tool_id":     None,
        "coming_soon": True,
        "intro":       "PDFforge Smart OCR converts scanned documents, photos of text, and image-based PDFs into fully searchable and selectable documents. Advanced OCR with table detection, deskew correction, and multi-language support.",
        "benefits":    [
            "Accurate text recognition for scanned documents",
            "Table structure detection and preservation",
            "Automatic deskew and image enhancement",
            "Multi-language OCR support",
            "Outputs searchable PDF or editable text",
        ],
        "use_cases":   "OCR invoices, contracts, receipts, books, forms, and any scanned document for search and editing.",
        "faqs": [
            {"q": "What is OCR?",                              "a": "OCR (Optical Character Recognition) converts images of text — such as scanned documents or photos — into machine-readable text that can be searched, copied, and edited."},
            {"q": "When will OCR be available?",               "a": "Smart OCR is currently in development and will be available soon. All existing tools are fully operational."},
            {"q": "What languages does Smart OCR support?",    "a": "Our OCR will support 50+ languages including English, French, German, Spanish, Arabic, Chinese, Japanese, and more."},
            {"q": "How accurate is the OCR?",                  "a": "For clean, well-lit scans, accuracy exceeds 99%. Our preprocessing pipeline corrects skew, noise, and contrast before recognition."},
        ],
        "related":     ["pdf-to-word", "compress-pdf", "merge-pdf"],
    },
}

# ─── Page template ─────────────────────────────────────────────────────────────

SEO_PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1.0"/>
<title>{{ page.title }}</title>
<meta name="description" content="{{ page.description }}"/>
<meta property="og:title" content="{{ page.title }}"/>
<meta property="og:description" content="{{ page.description }}"/>
<meta property="og:type" content="website"/>
<link rel="canonical" href="https://pdfforge.io/{{ slug }}"/>
<script type="application/ld+json">
{{ schema_json }}
</script>
<style>
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;margin:0;padding:0;background:#fff;color:#0A0A10;line-height:1.6}
.nav{background:#fff;border-bottom:1px solid rgba(0,0,0,0.07);padding:0 24px;height:64px;display:flex;align-items:center}
.nav a{text-decoration:none;color:#0A0A10;font-weight:700;font-size:17px}
.hero{background:linear-gradient(180deg,#FAFAFF,#fff);padding:72px 24px 56px;text-align:center;border-bottom:1px solid rgba(0,0,0,0.07)}
.hero h1{font-size:clamp(2rem,5vw,3rem);font-weight:800;letter-spacing:-0.04em;margin-bottom:16px;color:#0A0A10}
.hero h2{font-size:clamp(1rem,2vw,1.2rem);font-weight:400;color:#6B6B88;max-width:600px;margin:0 auto 28px}
.cta-btn{display:inline-block;background:#4F46E5;color:#fff;border:none;border-radius:12px;padding:14px 32px;font-size:15px;font-weight:700;cursor:pointer;text-decoration:none;box-shadow:0 8px 32px rgba(79,70,229,0.22);transition:all 0.2s}
.cta-btn:hover{background:#4338CA;transform:translateY(-2px)}
.content{max-width:860px;margin:0 auto;padding:56px 24px}
.section-h{font-size:1.4rem;font-weight:800;color:#0A0A10;margin-bottom:16px;letter-spacing:-0.02em}
.benefits{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px;margin:24px 0 40px}
.benefit{background:#F7F7FA;border:1px solid rgba(0,0,0,0.07);border-radius:12px;padding:14px 16px;font-size:14px;color:#32324A;display:flex;align-items:center;gap:10px}
.benefit::before{content:'✓';color:#059669;font-weight:700;flex-shrink:0}
.faq-list{display:flex;flex-direction:column;gap:14px;margin-top:24px}
.faq-item{background:#fff;border:1px solid rgba(0,0,0,0.07);border-radius:12px;padding:20px 22px;box-shadow:0 1px 3px rgba(0,0,0,0.06)}
.faq-q{font-weight:700;color:#0A0A10;margin-bottom:8px;font-size:15px}
.faq-a{color:#6B6B88;font-size:14px;line-height:1.7}
.coming-soon-banner{background:linear-gradient(135deg,#0A0A10,#1A1A26);color:#fff;border-radius:16px;padding:32px;text-align:center;margin-bottom:40px}
.coming-soon-banner h3{font-size:1.3rem;font-weight:700;margin-bottom:8px}
.cs-badge-lg{display:inline-block;background:rgba(129,140,248,0.15);border:1px solid rgba(129,140,248,0.3);color:#818CF8;padding:6px 18px;border-radius:20px;font-size:13px;font-weight:700;margin-bottom:16px}
.related-tools{display:flex;gap:10px;flex-wrap:wrap;margin-top:24px}
.related-link{display:inline-flex;align-items:center;gap:6px;background:#F7F7FA;border:1px solid rgba(0,0,0,0.1);border-radius:8px;padding:8px 16px;font-size:13px;font-weight:600;color:#4F46E5;text-decoration:none;transition:all 0.15s}
.related-link:hover{background:#EEEFF5;border-color:rgba(79,70,229,0.3)}
footer{background:#1A1A26;color:rgba(255,255,255,0.4);padding:32px 24px;text-align:center;font-size:13px;margin-top:64px}
footer a{color:rgba(129,140,248,0.7);text-decoration:none}
</style>
</head>
<body>
<nav class="nav">
  <a href="/">⚡ PDFforge</a>
</nav>

<div class="hero">
  <h1>{{ page.h1 }}</h1>
  <h2>{{ page.h2 }}</h2>
  {% if not page.get('coming_soon') %}
  <a href="/?tool={{ page.tool_id }}" class="cta-btn">Start Free — No Signup</a>
  {% else %}
  <span class="cta-btn" style="background:#6B6B88;cursor:default;box-shadow:none;">Coming Soon</span>
  {% endif %}
</div>

<div class="content">
  {% if page.get('coming_soon') %}
  <div class="coming-soon-banner">
    <div class="cs-badge-lg">🚀 Coming Soon</div>
    <h3>This Feature Is In Development</h3>
    <p style="color:rgba(255,255,255,0.55);font-size:14px;margin:0">We're building this tool right now. All other PDF tools are fully available while you wait.</p>
  </div>
  {% endif %}

  <h2 class="section-h">About This Tool</h2>
  <p style="color:#6B6B88;font-size:15px;line-height:1.75;margin-bottom:32px">{{ page.intro }}</p>

  <h2 class="section-h">Key Benefits</h2>
  <div class="benefits">
    {% for b in page.benefits %}
    <div class="benefit">{{ b }}</div>
    {% endfor %}
  </div>

  <p style="font-size:14px;color:#9898B0;margin-bottom:48px"><strong style="color:#0A0A10">Use cases:</strong> {{ page.use_cases }}</p>

  <h2 class="section-h">Frequently Asked Questions</h2>
  <div class="faq-list">
    {% for faq in page.faqs %}
    <div class="faq-item">
      <div class="faq-q">{{ faq.q }}</div>
      <div class="faq-a">{{ faq.a }}</div>
    </div>
    {% endfor %}
  </div>

  {% if page.related %}
  <h2 class="section-h" style="margin-top:48px">Related Tools</h2>
  <div class="related-tools">
    {% for r in page.related %}
    <a href="/{{ r }}" class="related-link">→ {{ r.replace('-', ' ').title() }}</a>
    {% endfor %}
  </div>
  {% endif %}
</div>

<footer>
  <p>© 2025 <a href="/">PDFforge</a> · Secure Cloud PDF Processing · All files automatically deleted after processing</p>
</footer>
</body>
</html>"""


def _build_schema(slug, page):
    """Generate JSON-LD structured data for the page."""
    app_schema = {
        "@context": "https://schema.org",
        "@type": "SoftwareApplication",
        "name": f"PDFforge — {page['h1']}",
        "applicationCategory": "BusinessApplication",
        "operatingSystem": "Web Browser",
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        "url": f"https://pdfforge.io/{slug}",
        "description": page["description"],
    }

    if page.get("faqs"):
        faq_schema = {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": faq["q"],
                    "acceptedAnswer": {"@type": "Answer", "text": faq["a"]},
                }
                for faq in page["faqs"]
            ],
        }
        return json.dumps([app_schema, faq_schema], indent=2)

    return json.dumps(app_schema, indent=2)


# ─── Dynamic route registration ────────────────────────────────────────────────

for _slug, _page_data in TOOL_PAGES.items():
    def _make_view(slug, page):
        def view():
            schema = _build_schema(slug, page)
            return render_template_string(
                SEO_PAGE_TEMPLATE,
                page=page,
                slug=slug,
                schema_json=schema,
            )
        view.__name__ = f"seo_{slug.replace('-', '_')}"
        return view

    bp.add_url_rule(f"/{_slug}", endpoint=f"seo_{_slug.replace('-','_')}", view_func=_make_view(_slug, _page_data))
