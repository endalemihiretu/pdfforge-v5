"""
server.py  —  PDFforge v4 — Professional Cloud PDF Platform
Production-ready Flask app with visual page editing, analytics, and AI coming soon.

Changes from v3:
  - Visual page delete & reorder via thumbnail API
  - Analytics event tracking (privacy-safe, hashed IPs)
  - AI features disabled — return "Coming Soon" (re-enable with AI_FEATURES_ENABLED=1)
  - Cleaner SaaS messaging throughout
  - New /api/thumbnails and /api/analytics/* endpoints
"""

import os
from flask import Flask, jsonify, send_from_directory, redirect
from dotenv import load_dotenv

load_dotenv()

BASE_DIR          = os.path.dirname(os.path.abspath(__file__))
LOCAL_STORAGE_DIR = os.environ.get("LOCAL_STORAGE_DIR", "storage/files")


def create_app() -> Flask:
    app = Flask(__name__)

    # Config
    app.config["MAX_CONTENT_LENGTH"] = int(os.environ.get("MAX_FILE_SIZE_MB", 50)) * 1024 * 1024
    from extensions import get_db_url
    app.config["SQLALCHEMY_DATABASE_URI"]        = get_db_url()
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "pool_pre_ping": True,
        "pool_recycle":  300,
        "pool_size":     5,
        "max_overflow":  10,
    }

    # Initialise DB
    from extensions import init_db
    init_db(app)

    # CORS
    @app.after_request
    def add_cors(response):
        response.headers["Access-Control-Allow-Origin"]  = "*"
        response.headers["Access-Control-Allow-Methods"] = "GET,POST,PUT,DELETE,OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = (
            "Content-Type,Authorization,X-Session-Id,X-API-Key"
        )
        response.headers["Access-Control-Expose-Headers"] = (
            "X-Pages,X-OCR-Used,X-AI-Used,X-Page-Count,X-Format,X-DPI,"
            "X-Original-Size,X-Compressed-Size,X-Reduction-Pct,X-Level,"
            "X-AI-Suggestion,X-Tables-Found,X-Language,X-Document-Id"
        )
        return response

    @app.before_request
    def handle_options():
        from flask import request
        if request.method == "OPTIONS":
            return jsonify({}), 200

    # Existing blueprints (UNCHANGED)
    from routes.merge        import bp as merge_bp
    from routes.split        import bp as split_bp
    from routes.convert      import bp as convert_bp
    from routes.images       import bp as images_bp
    from routes.rotate       import bp as rotate_bp
    from routes.delete_pages import bp as delete_bp
    from routes.compress     import bp as compress_bp
    from routes.reorder      import bp as reorder_bp
    from routes.ai           import bp as ai_bp
    from routes.thumbnails   import bp as thumbnails_bp
    from routes.analytics    import bp as analytics_bp
    from routes.seo_pages    import bp as seo_bp
    from routes.legal        import bp as legal_bp
    from routes.image_to_pdf import bp as img2pdf_bp
    # ── NEW v5 blueprints ──
    from routes.security   import bp as security_bp
    from routes.watermark  import bp as watermark_bp
    from routes.redact     import bp as redact_bp
    from routes.utilities  import bp as utilities_bp

    for bp in (merge_bp, split_bp, convert_bp, images_bp,
               rotate_bp, delete_bp, compress_bp, reorder_bp,
               ai_bp, thumbnails_bp, analytics_bp, seo_bp, legal_bp, img2pdf_bp,
               security_bp, watermark_bp, redact_bp, utilities_bp):
        app.register_blueprint(bp)

    # Error handlers
    from middleware.error_handler import register_error_handlers
    register_error_handlers(app)

    # Serve stored files
    @app.route("/files/<path:key>")
    def serve_file(key):
        storage_backend = os.environ.get("STORAGE_BACKEND", "local")
        if storage_backend in ("s3", "r2", "minio"):
            from services.storage_service import refresh_download_url
            url = refresh_download_url(key)
            if url:
                return redirect(url)
            return jsonify({"error": "File not found"}), 404
        storage_base = os.path.join(BASE_DIR, LOCAL_STORAGE_DIR)
        directory    = os.path.join(storage_base, os.path.dirname(key))
        filename     = os.path.basename(key)
        return send_from_directory(directory, filename, as_attachment=True)

    # Health check (extended)
    @app.route("/health")
    def health():
        import pytesseract
        ocr_ok = True
        try:
            pytesseract.get_tesseract_version()
        except Exception:
            ocr_ok = False

        db_ok = True
        try:
            from models import db
            db.session.execute(db.text("SELECT 1"))
        except Exception:
            db_ok = False

        redis_ok = False
        try:
            import redis as redis_lib
            r = redis_lib.from_url(os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
                               socket_connect_timeout=1)
            r.ping()
            redis_ok = True
        except Exception:
            pass

        return jsonify({
            "status":        "ok",
            "version":       "4.0.0",
            "platform":      "PDFforge Cloud",
            "ai_features":   os.environ.get("AI_FEATURES_ENABLED", "0") == "1",
            "ocr":           ocr_ok,
            "storage":       os.environ.get("STORAGE_BACKEND", "local"),
            "database":      db_ok,
            "redis":         redis_ok,
        })

    @app.route("/")
    def frontend():
        return send_from_directory(BASE_DIR, "index.html")

    @app.route("/api")
    def api_info():
        return jsonify({
            "name":    "PDFforge API",
            "version": "4.0.0",
            "docs":    "https://pdfforge.io/docs",
            "routes": {
                "merge":     "POST /api/merge-pdf",
                "split":     "POST /api/split-pdf",
                "compress":  "POST /api/compress-pdf",
                "rotate":    "POST /api/rotate-pdf",
                "delete":    "POST /api/delete-pages",
                "reorder":   "POST /api/reorder-pdf",
                "thumbnails":"POST /api/thumbnails",
                "analytics": "POST /api/analytics/event",
                "config":    "GET  /api/analytics/config",
                "health":    "GET  /health",
            }
        })

    @app.route('/api/ui-config')
    def ui_config():
        from config.ui_content import get_frontend_config
        return jsonify(get_frontend_config())

    return app


# Ensure dirs
for _d in ("temp/uploads", "temp/output", LOCAL_STORAGE_DIR, "storage/faiss"):
    os.makedirs(os.path.join(BASE_DIR, _d), exist_ok=True)

app = create_app()

if __name__ == "__main__":
    port  = int(os.environ.get("PORT", 4000))
    debug = os.environ.get("FLASK_ENV", "development") == "development"
    print(f"\n🚀 PDFforge v3  →  http://localhost:{port}")
    print(f"🤖 Local AI:    enabled (HuggingFace Transformers)")
    print(f"💾 Storage:     {os.environ.get('STORAGE_BACKEND', 'local')}")
    print(f"🗄  Database:    {os.environ.get('DATABASE_URL', 'SQLite (dev)')}")
    app.run(host="0.0.0.0", port=port, debug=debug)
