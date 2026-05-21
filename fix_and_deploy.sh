#!/usr/bin/env bash
# =============================================================================
# PDFforge v5 — Full Pre-Deployment Fix & Health Check Script
# Run as: bash fix_and_deploy.sh
# VPS: Debian 12 | User: endalemihiretu59 | Path: ~/pdfforge-v5
# =============================================================================
set -euo pipefail

# ── Colours ──────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
BLUE='\033[0;34m'; BOLD='\033[1m'; NC='\033[0m'

ok()   { echo -e "${GREEN}  ✓ $*${NC}"; }
fail() { echo -e "${RED}  ✗ $*${NC}"; }
info() { echo -e "${BLUE}  → $*${NC}"; }
warn() { echo -e "${YELLOW}  ⚠ $*${NC}"; }
step() { echo -e "\n${BOLD}${BLUE}══ $* ══${NC}"; }

ERRORS=0
err() { fail "$*"; ((ERRORS++)) || true; }

# ── Config ────────────────────────────────────────────────────────────────────
APP_DIR="$HOME/pdfforge-v5"
VENV="$APP_DIR/venv"
PYTHON="$VENV/bin/python3"
PIP="$VENV/bin/pip"
SERVICE="pdfforge"
PORT=4000

cd "$APP_DIR"

# =============================================================================
# STEP 0 — Sanity: confirm we are in the right place
# =============================================================================
step "STEP 0 — Confirming project directory"
if [[ ! -f "$APP_DIR/server.py" ]]; then
    echo -e "${RED}ERROR: server.py not found in $APP_DIR${NC}"
    echo "Make sure you uploaded pdfforge_v5_fixed.zip and extracted it here."
    exit 1
fi
ok "Project directory: $APP_DIR"
ok "server.py found"

# =============================================================================
# STEP 1 — Virtualenv
# =============================================================================
step "STEP 1 — Virtualenv"
if [[ ! -d "$VENV" ]]; then
    info "Creating virtualenv at $VENV"
    python3 -m venv "$VENV"
    ok "Virtualenv created"
else
    ok "Virtualenv exists: $VENV"
fi

if [[ ! -f "$PYTHON" ]]; then
    err "Python not found at $PYTHON"
    exit 1
fi
ok "Python: $($PYTHON --version)"

# =============================================================================
# STEP 2 — System packages (apt)
# =============================================================================
step "STEP 2 — System packages"

MISSING_APT=()
for pkg in tesseract-ocr poppler-utils libmagic1 libmagic-dev redis-server; do
    if ! dpkg -s "$pkg" &>/dev/null; then
        MISSING_APT+=("$pkg")
    else
        ok "$pkg installed"
    fi
done

if [[ ${#MISSING_APT[@]} -gt 0 ]]; then
    info "Installing missing system packages: ${MISSING_APT[*]}"
    sudo apt-get update -qq
    sudo apt-get install -y -qq "${MISSING_APT[@]}"
    ok "System packages installed"
fi

# Check redis is running
if ! systemctl is-active --quiet redis-server 2>/dev/null; then
    info "Starting redis-server"
    sudo systemctl enable redis-server --quiet
    sudo systemctl start redis-server
fi
ok "Redis running"

# =============================================================================
# STEP 3 — Python packages
# =============================================================================
step "STEP 3 — Python packages"

info "Upgrading pip"
"$PIP" install --upgrade pip setuptools wheel -q

# Install core packages first (the ones that matter for the app)
info "Installing core packages..."
"$PIP" install -q \
    flask>=3.0.0 \
    flask-sqlalchemy>=3.1.0 \
    python-dotenv>=1.0.0 \
    gunicorn>=21.2.0 \
    pypdf>=4.0.0 \
    pdfplumber>=0.10.0 \
    pikepdf>=8.0.0 \
    pdf2image>=1.16.0 \
    python-docx>=1.1.0 \
    Pillow>=10.0.0 \
    img2pdf>=0.6.0 \
    pytesseract>=0.3.10 \
    python-magic>=0.4.27 \
    psycopg2-binary>=2.9.9 \
    sqlalchemy>=2.0.0 \
    redis>=5.0.0 \
    celery>=5.3.0 \
    boto3>=1.34.0 \
    numpy>=1.26.0 \
    langdetect>=1.0.9 \
    scikit-learn>=1.4.0

ok "Core packages installed"

# PyMuPDF — the critical one causing all import failures
info "Installing PyMuPDF (fitz)..."
"$PIP" install -q "pymupdf>=1.24.0"

# Verify fitz is importable
if "$PYTHON" -c "import fitz; print('PyMuPDF', fitz.__version__)" 2>/dev/null; then
    ok "PyMuPDF (fitz) OK"
else
    warn "Standard pymupdf failed — trying pymupdf-binary fallback"
    "$PIP" install -q pymupdf-binary 2>/dev/null || true
    if ! "$PYTHON" -c "import fitz" 2>/dev/null; then
        err "PyMuPDF (fitz) could not be installed — PDF rendering will fail"
    fi
fi

# Optional heavy packages — skip if they fail, app works without them
info "Installing optional packages (skip on failure)..."
"$PIP" install -q opencv-python-headless>=4.9.0 2>/dev/null && ok "opencv-python-headless" || warn "opencv skipped (optional)"
"$PIP" install -q openai>=1.0.0 2>/dev/null && ok "openai" || warn "openai skipped (optional)"

# PaddleOCR is huge and fragile — skip unless explicitly needed
# "$PIP" install -q paddlepaddle paddleocr 2>/dev/null || warn "PaddleOCR skipped (optional, 2GB)"

# PyTorch CPU — also huge, skip unless AI is enabled
# "$PIP" install -q torch --index-url https://download.pytorch.org/whl/cpu 2>/dev/null || warn "torch skipped"

ok "Package installation complete"

# =============================================================================
# STEP 4 — Directories
# =============================================================================
step "STEP 4 — Required directories"

REQUIRED_DIRS=(
    "temp/uploads"
    "temp/output"
    "storage/files"
    "storage/meta"
    "storage/faiss"
    "static/js"
    "logs"
)

for dir in "${REQUIRED_DIRS[@]}"; do
    if [[ ! -d "$APP_DIR/$dir" ]]; then
        mkdir -p "$APP_DIR/$dir"
        info "Created: $dir"
    else
        ok "$dir"
    fi
done

# Fix permissions
chmod 755 "$APP_DIR/storage/files"
chmod 755 "$APP_DIR/storage/meta"
chmod 755 "$APP_DIR/storage/faiss"
chmod 755 "$APP_DIR/temp/uploads"
chmod 755 "$APP_DIR/temp/output"
ok "Directory permissions set"

# Ensure static/js/cookie-consent.js exists (referenced by index.html)
if [[ ! -f "$APP_DIR/static/js/cookie-consent.js" ]]; then
    cat > "$APP_DIR/static/js/cookie-consent.js" << 'JSEOF'
// PDFforge cookie consent — minimal stub (no tracking, GDPR-safe)
(function() {
    if (typeof window === 'undefined') return;
    // No cookies set — zero data retention platform
    console.debug('[PDFforge] Zero-tracking mode active.');
})();
JSEOF
    ok "static/js/cookie-consent.js created"
else
    ok "static/js/cookie-consent.js"
fi

# =============================================================================
# STEP 5 — .env file
# =============================================================================
step "STEP 5 — Environment variables (.env)"

ENV_FILE="$APP_DIR/.env"

if [[ ! -f "$ENV_FILE" ]]; then
    warn ".env not found — creating with safe defaults"
    cat > "$ENV_FILE" << ENVEOF
# PDFforge v5 — Environment Configuration
# !! Change SECRET_KEY to a long random string before going live !!

# Flask
FLASK_ENV=production
SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_hex(32))")
PORT=4000

# Storage — local filesystem (change to s3/r2 for cloud)
STORAGE_BACKEND=local
LOCAL_STORAGE_DIR=storage/files
LOCAL_META_DIR=storage/meta
PUBLIC_BASE_URL=http://34.45.93.99:4000
OUTPUT_RETENTION_HOURS=2
UPLOAD_RETENTION_HOURS=1

# File size limit (MB)
MAX_FILE_SIZE_MB=50

# Database — SQLite default (set DATABASE_URL for PostgreSQL)
SQLITE_PATH=storage/pdfforge.db

# Redis
REDIS_URL=redis://localhost:6379/0

# AI features (disabled by default — set to 1 to enable)
AI_FEATURES_ENABLED=0

# Download URL expiry (seconds)
DOWNLOAD_URL_EXPIRY_HOURS=4

# Optional — leave blank if not using S3/R2
# S3_BUCKET=
# S3_ACCESS_KEY=
# S3_SECRET_KEY=
# S3_ENDPOINT_URL=
# S3_REGION=auto
ENVEOF
    ok ".env created with secure defaults"
else
    ok ".env exists"
fi

# Validate required keys are present
REQUIRED_ENV=(SECRET_KEY FLASK_ENV PORT STORAGE_BACKEND PUBLIC_BASE_URL)
for key in "${REQUIRED_ENV[@]}"; do
    if grep -q "^${key}=" "$ENV_FILE" 2>/dev/null; then
        ok ".env has $key"
    else
        warn "$key missing from .env — adding default"
        case "$key" in
            SECRET_KEY)      echo "SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_hex(32))")" >> "$ENV_FILE" ;;
            FLASK_ENV)       echo "FLASK_ENV=production" >> "$ENV_FILE" ;;
            PORT)            echo "PORT=4000" >> "$ENV_FILE" ;;
            STORAGE_BACKEND) echo "STORAGE_BACKEND=local" >> "$ENV_FILE" ;;
            PUBLIC_BASE_URL) echo "PUBLIC_BASE_URL=http://34.45.93.99:4000" >> "$ENV_FILE" ;;
        esac
    fi
done

# =============================================================================
# STEP 6 — Python import check
# =============================================================================
step "STEP 6 — Import check (all services + routes)"

IMPORT_ERRORS=0
check_import() {
    local module="$1"
    if "$PYTHON" -c "import sys; sys.path.insert(0,'$APP_DIR'); __import__('$module')" 2>/dev/null; then
        ok "$module"
    else
        local err_msg
        err_msg=$("$PYTHON" -c "import sys; sys.path.insert(0,'$APP_DIR'); __import__('$module')" 2>&1 | tail -1)
        fail "$module — $err_msg"
        ((IMPORT_ERRORS++)) || true
    fi
}

cd "$APP_DIR"
# Load env for import checks
export $(grep -v '^#' .env | grep -v '^$' | xargs) 2>/dev/null || true

info "Checking services..."
check_import "services.pdf_service"
check_import "services.storage_service"
check_import "services.convert_service"
check_import "services.image_service"
check_import "services.image_to_pdf_service"
check_import "services.watermark_service"
check_import "services.security_service"
check_import "services.redaction_service"
check_import "services.document_utilities_service"

info "Checking routes..."
check_import "routes.merge"
check_import "routes.split"
check_import "routes.compress"
check_import "routes.rotate"
check_import "routes.delete_pages"
check_import "routes.reorder"
check_import "routes.images"
check_import "routes.convert"
check_import "routes.image_to_pdf"
check_import "routes.thumbnails"
check_import "routes.ai"
check_import "routes.analytics"
check_import "routes.security"
check_import "routes.watermark"
check_import "routes.redact"
check_import "routes.utilities"

info "Checking middleware..."
check_import "middleware.validate"
check_import "middleware.error_handler"

if [[ $IMPORT_ERRORS -gt 0 ]]; then
    err "$IMPORT_ERRORS import error(s) — check output above"
else
    ok "All imports clean"
fi

# =============================================================================
# STEP 7 — Full server import test
# =============================================================================
step "STEP 7 — Full server import test"

cd "$APP_DIR"
export $(grep -v '^#' .env | grep -v '^$' | xargs) 2>/dev/null || true

if "$PYTHON" -c "
import sys
sys.path.insert(0, '$APP_DIR')
try:
    import server
    print('OK — app created successfully')
except Exception as e:
    print(f'FAIL: {e}')
    sys.exit(1)
" 2>&1; then
    ok "server.py imports cleanly"
else
    err "server.py import failed — check output above"
fi

# =============================================================================
# STEP 8 — Systemd service
# =============================================================================
step "STEP 8 — Systemd service"

SERVICE_FILE="/etc/systemd/system/${SERVICE}.service"

if [[ ! -f "$SERVICE_FILE" ]]; then
    info "Creating systemd service at $SERVICE_FILE"
    sudo tee "$SERVICE_FILE" > /dev/null << SVCEOF
[Unit]
Description=PDFforge v5 — Flask PDF Platform
After=network.target redis-server.service
Requires=redis-server.service

[Service]
Type=notify
User=${USER}
Group=${USER}
WorkingDirectory=${APP_DIR}
EnvironmentFile=${APP_DIR}/.env
ExecStart=${VENV}/bin/gunicorn server:app \\
    --bind 0.0.0.0:${PORT} \\
    --workers 3 \\
    --worker-class sync \\
    --worker-connections 1000 \\
    --timeout 120 \\
    --keep-alive 5 \\
    --max-requests 1000 \\
    --max-requests-jitter 50 \\
    --access-logfile ${APP_DIR}/logs/access.log \\
    --error-logfile ${APP_DIR}/logs/error.log \\
    --log-level info
ExecReload=/bin/kill -s HUP \$MAINPID
KillMode=mixed
TimeoutStopSec=5
PrivateTmp=true
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
SVCEOF
    sudo systemctl daemon-reload
    ok "Systemd service created"
else
    ok "Systemd service file exists: $SERVICE_FILE"

    # Verify it points to the right paths
    if grep -q "$APP_DIR" "$SERVICE_FILE" && grep -q "$VENV" "$SERVICE_FILE"; then
        ok "Service paths look correct"
    else
        warn "Service file may have wrong paths — updating"
        sudo sed -i "s|WorkingDirectory=.*|WorkingDirectory=${APP_DIR}|" "$SERVICE_FILE"
        sudo sed -i "s|ExecStart=.*gunicorn|ExecStart=${VENV}/bin/gunicorn|" "$SERVICE_FILE"
        sudo sed -i "s|EnvironmentFile=.*|EnvironmentFile=${APP_DIR}/.env|" "$SERVICE_FILE"
        sudo systemctl daemon-reload
        ok "Service paths updated"
    fi
fi

sudo systemctl enable "$SERVICE" --quiet
ok "Service enabled on boot"

# =============================================================================
# STEP 9 — Nginx config
# =============================================================================
step "STEP 9 — Nginx config"

NGINX_CONF="/etc/nginx/sites-available/pdfforge"
NGINX_ENABLED="/etc/nginx/sites-enabled/pdfforge"

if ! command -v nginx &>/dev/null; then
    info "Installing nginx"
    sudo apt-get install -y -qq nginx
fi

# Write the correct nginx config for this VPS (HTTP, no SSL needed for raw IP)
sudo tee "$NGINX_CONF" > /dev/null << NGINXEOF
# PDFforge v5 — Nginx config
# Server: 34.45.93.99 | Port 80 → Gunicorn :4000

server {
    listen 80;
    server_name 34.45.93.99 _;

    # Max upload size — match Flask config
    client_max_body_size 55m;
    client_body_timeout  300s;

    # Rate limiting
    limit_req_zone \$binary_remote_addr zone=api_limit:10m rate=60r/m;

    # ── File downloads (served directly by nginx — faster) ───────────────
    location /files/ {
        alias ${APP_DIR}/storage/files/;
        expires 2h;
        add_header Cache-Control "private, max-age=7200";
        add_header X-Content-Type-Options nosniff;
    }

    # ── Static assets ─────────────────────────────────────────────────────
    location /static/ {
        alias ${APP_DIR}/static/;
        expires 7d;
        add_header Cache-Control "public, max-age=604800";
    }

    # ── Upload endpoints — longer timeouts ────────────────────────────────
    location ~ ^/api/(merge|split|compress|rotate|delete|reorder|thumbnails|pdf-to|images|protect|unlock|watermark|redact|add-page|crop|repair|compare|v2/) {
        limit_req zone=api_limit burst=10 nodelay;
        proxy_pass         http://127.0.0.1:${PORT};
        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
        proxy_connect_timeout 10s;
        proxy_set_header   Host \$host;
        proxy_set_header   X-Real-IP \$remote_addr;
        proxy_set_header   X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto \$scheme;
        proxy_buffering    off;
        proxy_request_buffering off;
    }

    # ── All other routes → Flask ──────────────────────────────────────────
    location / {
        proxy_pass         http://127.0.0.1:${PORT};
        proxy_read_timeout 120s;
        proxy_set_header   Host \$host;
        proxy_set_header   X-Real-IP \$remote_addr;
        proxy_set_header   X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto \$scheme;
    }
}
NGINXEOF

# Enable site
if [[ ! -L "$NGINX_ENABLED" ]]; then
    sudo ln -sf "$NGINX_CONF" "$NGINX_ENABLED"
    info "Nginx site enabled"
fi

# Remove default site if it conflicts
if [[ -f "/etc/nginx/sites-enabled/default" ]]; then
    sudo rm -f /etc/nginx/sites-enabled/default
    warn "Removed default nginx site (was conflicting)"
fi

# Test nginx config
if sudo nginx -t 2>/dev/null; then
    ok "Nginx config valid"
    sudo systemctl reload nginx 2>/dev/null || sudo systemctl restart nginx
    ok "Nginx reloaded"
else
    sudo nginx -t
    err "Nginx config has errors — fix above and re-run"
fi

# =============================================================================
# STEP 10 — Start / Restart application
# =============================================================================
step "STEP 10 — Starting PDFforge service"

# Stop cleanly first
sudo systemctl stop "$SERVICE" 2>/dev/null || true
sleep 1

# Kill any stray gunicorn on our port
if lsof -ti ":$PORT" &>/dev/null; then
    info "Killing stray process on port $PORT"
    kill -9 $(lsof -ti ":$PORT") 2>/dev/null || true
    sleep 1
fi

sudo systemctl start "$SERVICE"
sleep 3

if systemctl is-active --quiet "$SERVICE"; then
    ok "PDFforge service is running"
else
    err "PDFforge service failed to start"
    echo ""
    echo -e "${YELLOW}Last 30 lines of logs:${NC}"
    sudo journalctl -u "$SERVICE" -n 30 --no-pager
    exit 1
fi

# =============================================================================
# STEP 11 — Health check
# =============================================================================
step "STEP 11 — Health check"

info "Waiting for app to be ready..."
READY=0
for i in {1..15}; do
    if curl -sf "http://localhost:$PORT/health" &>/dev/null; then
        READY=1
        break
    fi
    sleep 2
done

if [[ $READY -eq 0 ]]; then
    err "Health check failed after 30s"
    echo ""
    echo -e "${YELLOW}Service logs:${NC}"
    sudo journalctl -u "$SERVICE" -n 40 --no-pager
    exit 1
fi

# Pretty print the health response
HEALTH=$(curl -s "http://localhost:$PORT/health")
echo ""
echo -e "${BOLD}Health check response:${NC}"
echo "$HEALTH" | python3 -m json.tool 2>/dev/null || echo "$HEALTH"

# Validate key fields
if echo "$HEALTH" | grep -q '"status": "ok"'; then
    ok "status: ok"
else
    err "status not ok in health response"
fi

# Test a real API endpoint
API_TEST=$(curl -sf "http://localhost:$PORT/api" | python3 -m json.tool 2>/dev/null)
if [[ -n "$API_TEST" ]]; then
    ok "/api info endpoint responding"
else
    warn "/api endpoint returned empty response"
fi

# Test nginx is forwarding correctly
NGINX_TEST=$(curl -sf "http://34.45.93.99/health" 2>/dev/null || curl -sf "http://localhost/health" 2>/dev/null)
if echo "$NGINX_TEST" | grep -q '"status"'; then
    ok "Nginx is forwarding traffic correctly"
else
    warn "Nginx check inconclusive — may need external test"
fi

# =============================================================================
# STEP 12 — Final summary
# =============================================================================
step "FINAL SUMMARY"

echo ""
echo -e "${BOLD}Process status:${NC}"
systemctl is-active --quiet "$SERVICE"     && ok "pdfforge (gunicorn) — active" || err "pdfforge — INACTIVE"
systemctl is-active --quiet nginx          && ok "nginx — active"               || err "nginx — INACTIVE"
systemctl is-active --quiet redis-server   && ok "redis — active"               || warn "redis — inactive (optional)"

echo ""
echo -e "${BOLD}Endpoints:${NC}"
echo -e "  ${GREEN}Frontend:${NC}     http://34.45.93.99/"
echo -e "  ${GREEN}Health:${NC}       http://34.45.93.99/health"
echo -e "  ${GREEN}API info:${NC}     http://34.45.93.99/api"

echo ""
if [[ $ERRORS -eq 0 ]]; then
    echo -e "${GREEN}${BOLD}✓ All checks passed — PDFforge v5 is live!${NC}"
else
    echo -e "${RED}${BOLD}✗ $ERRORS error(s) need attention — check output above${NC}"
    exit 1
fi

echo ""
echo -e "${BLUE}Useful commands:${NC}"
echo "  sudo journalctl -u pdfforge -f          # live logs"
echo "  sudo systemctl restart pdfforge          # restart app"
echo "  sudo systemctl status pdfforge           # service status"
echo "  tail -f $APP_DIR/logs/error.log         # gunicorn errors"
echo "  curl -s http://localhost:4000/health     # health check"
