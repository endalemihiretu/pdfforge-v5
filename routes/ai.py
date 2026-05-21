"""
routes/ai.py
AI endpoints — TEMPORARILY DISABLED for production stability.

All routes return a "Coming Soon" response (HTTP 503).
To re-enable: set AI_FEATURES_ENABLED=1 in your .env.
"""

import os
from flask import Blueprint, jsonify

bp = Blueprint("ai", __name__)

AI_ENABLED = os.environ.get("AI_FEATURES_ENABLED", "0") == "1"

COMING_SOON = {
    "success": False,
    "coming_soon": True,
    "message": "This AI feature is coming soon. Stay tuned for updates!",
    "status": "unavailable",
}

_AI_ROUTES = [
    ("/api/ai/summarize",             ["POST"]),
    ("/api/ai/keywords",              ["POST"]),
    ("/api/ai/invoice",               ["POST"]),
    ("/api/ai/chat",                  ["POST"]),
    ("/api/ai/detect-blank-pages",    ["POST"]),
    ("/api/v2/classify",              ["POST"]),
    ("/api/v2/extract",               ["POST"]),
    ("/api/v2/ocr",                   ["POST"]),
    ("/api/v2/convert/scanned",       ["POST"]),
    ("/api/v2/search",                ["POST"]),
]


def _coming_soon():
    return jsonify(COMING_SOON), 503


# Dynamically register all AI routes
for _path, _methods in _AI_ROUTES:
    _ep = "ai_" + _path.replace("/", "_").strip("_")
    bp.add_url_rule(_path, endpoint=_ep, view_func=_coming_soon, methods=_methods)
