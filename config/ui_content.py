"""
config/ui_content.py
Centralized UI content and feature flag configuration for PDFforge.

All user-facing copy, feature states, and product configuration lives here.
This avoids hardcoding content in templates or frontend JS.

The /api/ui-config endpoint exposes a safe subset to the frontend.
Sensitive keys (ADMIN_TOKEN, etc.) are never included in API responses.

Usage:
    from config.ui_content import UI_CONFIG, FEATURE_FLAGS, get_frontend_config
"""

import os

# ─── FEATURE FLAGS ─────────────────────────────────────────────────────────────
# Toggle individual features without code changes.
# All flags can be overridden by environment variables.

FEATURE_FLAGS = {
    # AI features — disabled until AI pipeline is production-validated
    "ai_summarize":      os.environ.get("FF_AI_SUMMARIZE",    "0") == "1",
    "ai_chat":           os.environ.get("FF_AI_CHAT",         "0") == "1",
    "ai_classify":       os.environ.get("FF_AI_CLASSIFY",     "0") == "1",
    "ai_extract":        os.environ.get("FF_AI_EXTRACT",      "0") == "1",
    "smart_ocr":         os.environ.get("FF_SMART_OCR",       "0") == "1",

    # Core tools — all enabled
    "merge":             os.environ.get("FF_MERGE",           "1") == "1",
    "split":             os.environ.get("FF_SPLIT",           "1") == "1",
    "compress":          os.environ.get("FF_COMPRESS",        "1") == "1",
    "rotate":            os.environ.get("FF_ROTATE",          "1") == "1",
    "delete_pages":      os.environ.get("FF_DELETE_PAGES",    "1") == "1",
    "reorder":           os.environ.get("FF_REORDER",         "1") == "1",
    "pdf_to_images":     os.environ.get("FF_PDF_TO_IMAGES",   "1") == "1",
    "pdf_to_word":       os.environ.get("FF_PDF_TO_WORD",     "1") == "1",

    # Monetization (future)
    "subscriptions":     os.environ.get("FF_SUBSCRIPTIONS",   "0") == "1",
    "api_access":        os.environ.get("FF_API_ACCESS",      "0") == "1",

    # AdSense
    "adsense":           os.environ.get("FF_ADSENSE",         "0") == "1",
    "adsense_client_id": os.environ.get("ADSENSE_CLIENT_ID",  ""),

    # Analytics integrations
    "google_analytics":  os.environ.get("FF_GA",              "0") == "1",
    "ga_measurement_id": os.environ.get("GA_MEASUREMENT_ID",  ""),
    "posthog":           os.environ.get("FF_POSTHOG",         "0") == "1",
    "posthog_key":       os.environ.get("POSTHOG_API_KEY",    ""),
    "sentry":            os.environ.get("FF_SENTRY",          "0") == "1",
    "sentry_dsn":        os.environ.get("SENTRY_DSN",         ""),
}

# ─── PLATFORM STATISTICS ───────────────────────────────────────────────────────
# Configurable homepage statistics — update without redeploying.

PLATFORM_STATS = {
    "pdfs_processed":  os.environ.get("STAT_PDFS_PROCESSED", "100M+"),
    "data_processed":  os.environ.get("STAT_DATA_PROCESSED", "10PB+"),
    "global_users":    os.environ.get("STAT_GLOBAL_USERS",   "50,000+"),
    "uptime":          os.environ.get("STAT_UPTIME",         "99.9%"),
    "countries":       os.environ.get("STAT_COUNTRIES",      "190+"),
    "avg_speed":       os.environ.get("STAT_AVG_SPEED",      "<3s"),
}

# ─── HOMEPAGE COPY ─────────────────────────────────────────────────────────────

HOMEPAGE_COPY = {
    "hero_eyebrow":  "Enterprise Cloud PDF Platform",
    "hero_h1":       "The PDF Platform Built for Scale",
    "hero_sub":      "Process, edit and transform PDF documents with enterprise-grade security. Trusted by professionals in 190+ countries — no account required.",
    "cta_primary":   "Start Processing Free",
    "cta_secondary": "Explore All Tools →",
    "tools_section_title":  "Every Tool You Need, Ready in Seconds",
    "tools_section_sub":    "Professional-grade PDF processing in your browser — no installation, no account, just results.",
    "ai_section_title":     "AI-Powered Document Intelligence",
    "ai_section_sub":       "Intelligent document tools powered by advanced AI — in active development and launching soon.",
    "trust_section_title":  "Built for Enterprise Trust",
    "trust_section_sub":    "Security isn't an afterthought — it's the foundation of everything we build.",
}

# ─── TOOL DEFINITIONS ──────────────────────────────────────────────────────────
# Single source of truth for all tool metadata.

TOOLS = [
    {
        "id": "merge", "name": "Merge PDFs", "icon": "⊕", "color": "blue",
        "desc": "Combine multiple PDF files into one seamless document.",
        "endpoint": "/api/merge-pdf", "multi": True, "visual": False,
        "out_ext": ".pdf", "active": True,
        "seo_page": "/merge-pdf",
    },
    {
        "id": "split", "name": "Split PDF", "icon": "✂", "color": "blue",
        "desc": "Extract specific pages or ranges into a new PDF.",
        "endpoint": "/api/split-pdf", "multi": False, "visual": False,
        "out_ext": ".pdf", "active": True,
        "seo_page": "/split-pdf",
    },
    {
        "id": "compress", "name": "Compress PDF", "icon": "⚡", "color": "amber",
        "desc": "Reduce file size while keeping document quality.",
        "endpoint": "/api/compress-pdf", "multi": False, "visual": False,
        "out_ext": ".pdf", "active": True,
        "seo_page": "/compress-pdf",
    },
    {
        "id": "rotate", "name": "Rotate Pages", "icon": "↻", "color": "green",
        "desc": "Rotate one or all pages to the correct orientation.",
        "endpoint": "/api/rotate-pdf", "multi": False, "visual": False,
        "out_ext": ".pdf", "active": True,
    },
    {
        "id": "delete", "name": "Delete Pages", "icon": "🗑", "color": "rose",
        "desc": "Visually select and remove pages with a single click.",
        "endpoint": "/api/delete-pages", "multi": False, "visual": True,
        "out_ext": ".pdf", "active": True,
        "seo_page": "/delete-pages",
    },
    {
        "id": "reorder", "name": "Reorder Pages", "icon": "⇅", "color": "blue",
        "desc": "Drag and drop pages into your desired order.",
        "endpoint": "/api/reorder-pdf", "multi": False, "visual": True,
        "out_ext": ".pdf", "active": True,
        "seo_page": "/reorder-pages",
    },
    {
        "id": "pdf-to-images", "name": "PDF to Images", "icon": "🖼", "color": "green",
        "desc": "Export pages as PNG, JPG, or WebP images.",
        "endpoint": "/api/pdf-to-images", "multi": False, "visual": False,
        "out_ext": ".zip", "active": True,
    },
    {
        "id": "pdf-to-word", "name": "PDF to Word", "icon": "📝", "color": "blue",
        "desc": "Convert any PDF to an editable Word document.",
        "endpoint": "/api/pdf-to-word", "multi": False, "visual": False,
        "out_ext": ".docx", "active": True,
        "seo_page": "/pdf-to-word",
    },
]

AI_FEATURES = [
    {
        "id": "ai-summarize", "icon": "✦", "name": "AI Summarize",
        "desc": "Structured summaries with key points and insights extracted automatically.",
        "coming_soon": True, "flag": "ai_summarize",
    },
    {
        "id": "ai-chat", "icon": "💬", "name": "Chat with PDF",
        "desc": "Ask natural-language questions about contracts, reports, research papers.",
        "coming_soon": True, "flag": "ai_chat",
    },
    {
        "id": "ai-classify", "icon": "🏷", "name": "Document Classify",
        "desc": "Auto-detect document type: invoice, contract, resume, medical record.",
        "coming_soon": True, "flag": "ai_classify",
    },
    {
        "id": "ai-extract", "icon": "⛏", "name": "Field Extraction",
        "desc": "Pull emails, dates, totals, and structured data from any document.",
        "coming_soon": True, "flag": "ai_extract",
    },
    {
        "id": "smart-ocr", "icon": "📷", "name": "Smart OCR",
        "desc": "Advanced recognition with table detection, deskew, and denoise.",
        "coming_soon": True, "flag": "smart_ocr",
    },
]

# ─── TRUST MESSAGING ───────────────────────────────────────────────────────────
# User-facing security and privacy messages — never expose backend details.

TRUST_MESSAGES = {
    "processing":    "Securely processed in the cloud",
    "completion":    "Processing complete",
    "ready":         "Your PDF is ready",
    "deleted":       "Files automatically removed after download",
    "secure":        "Secure cloud processing",
    "privacy":       "Privacy-focused document handling",
    "no_account":    "No account required",
    "no_storage":    "Zero data retention — files deleted after processing",
}

# Messages that should NEVER appear in the UI:
FORBIDDEN_UI_MESSAGES = [
    "Local Storage", "Stored Locally", "Local AI", "Temporary Cache",
    "CPU Processing", "Redis Queue", "Celery Task", "AI Worker",
    "Backend Processing", "Saved to Disk", "Permanently Saved",
    "Stored Permanently", "Processing in Local Engine",
]

# ─── FRONTEND CONFIG (safe to expose via API) ─────────────────────────────────

def get_frontend_config() -> dict:
    """
    Returns configuration safe to expose to the frontend via /api/ui-config.
    Never includes secrets, tokens, or sensitive env values.
    """
    return {
        "stats":     PLATFORM_STATS,
        "copy":      HOMEPAGE_COPY,
        "features":  {k: v for k, v in FEATURE_FLAGS.items()
                      if k not in ("posthog_key", "sentry_dsn", "adsense_client_id", "ga_measurement_id")},
        "analytics": {
            "ga_enabled":     FEATURE_FLAGS["google_analytics"],
            "ga_id":          FEATURE_FLAGS["ga_measurement_id"] if FEATURE_FLAGS["google_analytics"] else "",
            "posthog":        FEATURE_FLAGS["posthog"],
            "sentry":         FEATURE_FLAGS["sentry"],
        },
        "adsense": {
            "enabled":    FEATURE_FLAGS["adsense"],
            "client_id":  FEATURE_FLAGS["adsense_client_id"] if FEATURE_FLAGS["adsense"] else "",
        },
        "tools":      [t for t in TOOLS if FEATURE_FLAGS.get(t["id"].replace("-", "_"), True)],
        "ai_features": AI_FEATURES,
    }
