"""
routes/analytics.py
POST /api/analytics/event  — log a usage event (tool used, processing time, etc.)
GET  /api/analytics/stats  — aggregate stats for admin dashboard
GET  /api/analytics/config — public platform stats (PDFs processed, users, uptime)

All personally identifying data (IP) is stored hashed for privacy.
"""

import os
import hashlib
import datetime
from flask import Blueprint, request, jsonify

bp = Blueprint("analytics", __name__)


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _hash_ip(ip: str) -> str:
    """One-way hash IP address for privacy-safe analytics."""
    return hashlib.sha256((ip + os.environ.get("IP_SALT", "pdfforge_salt")).encode()).hexdigest()[:16]


def _get_ip() -> str:
    """Extract real IP, respecting common proxy headers."""
    for header in ("X-Forwarded-For", "X-Real-IP", "CF-Connecting-IP"):
        val = request.headers.get(header)
        if val:
            return val.split(",")[0].strip()
    return request.remote_addr or "unknown"


# ─── Routes ───────────────────────────────────────────────────────────────────

@bp.route("/api/analytics/event", methods=["POST"])
def log_event():
    """
    Log a tool usage event. Called by the frontend after each successful operation.

    JSON body:
        tool_used        — e.g. "merge", "compress", "delete"
        processing_time  — milliseconds (optional)
        file_size        — bytes (optional)
        success          — bool (optional, default true)
    """
    data = request.get_json(silent=True) or {}

    try:
        from models import db, AnalyticsEvent
        event = AnalyticsEvent(
            event_type=data.get("tool_used", "unknown"),
            ip_hash=_hash_ip(_get_ip()),
            file_size=data.get("file_size"),
            processing_time_ms=data.get("processing_time"),
            tool_used=data.get("tool_used"),
            success=data.get("success", True),
            created_at=datetime.datetime.utcnow(),
        )
        db.session.add(event)
        db.session.commit()
    except Exception:
        # Analytics errors must never break the product
        pass

    return jsonify({"ok": True})


@bp.route("/api/analytics/config", methods=["GET"])
def public_config():
    """
    Return configurable public platform statistics displayed on the homepage.
    Values come from environment variables so they can be updated without a deploy.
    """
    return jsonify({
        "pdfs_processed":  os.environ.get("STAT_PDFS_PROCESSED", "100M+"),
        "data_processed":  os.environ.get("STAT_DATA_PROCESSED", "10PB+"),
        "global_users":    os.environ.get("STAT_GLOBAL_USERS", "50,000+"),
        "uptime":          os.environ.get("STAT_UPTIME", "99.9%"),
        "countries":       os.environ.get("STAT_COUNTRIES", "190+"),
        "avg_speed":       os.environ.get("STAT_AVG_SPEED", "<3s"),
    })


@bp.route("/api/analytics/stats", methods=["GET"])
def admin_stats():
    """
    Aggregate analytics — protected by ADMIN_TOKEN env var.
    Returns daily counts, top tools, average processing time.
    """
    token = request.headers.get("X-Admin-Token", "")
    if token != os.environ.get("ADMIN_TOKEN", ""):
        return jsonify({"error": "Unauthorized"}), 401

    try:
        from models import db, AnalyticsEvent
        from sqlalchemy import func

        today = datetime.date.today()
        week_ago = today - datetime.timedelta(days=7)

        total_today = db.session.query(func.count(AnalyticsEvent.id)).filter(
            func.date(AnalyticsEvent.created_at) == today
        ).scalar() or 0

        total_week = db.session.query(func.count(AnalyticsEvent.id)).filter(
            AnalyticsEvent.created_at >= week_ago
        ).scalar() or 0

        top_tools = db.session.query(
            AnalyticsEvent.tool_used,
            func.count(AnalyticsEvent.id).label("count")
        ).group_by(AnalyticsEvent.tool_used).order_by(func.count(AnalyticsEvent.id).desc()).limit(10).all()

        avg_time = db.session.query(func.avg(AnalyticsEvent.processing_time_ms)).scalar()

        return jsonify({
            "total_today": total_today,
            "total_week": total_week,
            "top_tools": [{"tool": t, "count": c} for t, c in top_tools],
            "avg_processing_ms": round(avg_time or 0, 1),
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500
