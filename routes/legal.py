"""
routes/legal.py
Legal and informational pages required for AdSense approval and trust.

Pages:
  GET /privacy-policy
  GET /terms-of-service
  GET /cookie-policy
  GET /about
  GET /contact
  GET /blog                  (placeholder)
  GET /sitemap.xml
  GET /robots.txt
"""

from datetime import datetime
from flask import Blueprint, Response, render_template_string

bp = Blueprint("legal", __name__)

YEAR = datetime.now().year

# ─── Shared layout ────────────────────────────────────────────────────────────

LEGAL_SHELL = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/><meta name="viewport" content="width=device-width,initial-scale=1.0"/>
<title>{{ title }} — PDFforge</title>
<meta name="description" content="{{ meta_desc }}"/>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#fff;color:#0A0A10;line-height:1.65;-webkit-font-smoothing:antialiased}
.nav{background:#fff;border-bottom:1px solid rgba(0,0,0,0.07);padding:0 24px;height:64px;display:flex;align-items:center}
.nav a{text-decoration:none;font-weight:700;font-size:17px;color:#0A0A10;display:flex;align-items:center;gap:8px}
.page-hero{background:#F7F7FA;border-bottom:1px solid rgba(0,0,0,0.07);padding:56px 24px 40px}
.page-hero-in{max-width:820px;margin:0 auto}
.page-tag{font-size:11px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:#4F46E5;margin-bottom:8px}
.page-h{font-size:clamp(1.8rem,4vw,2.8rem);font-weight:800;letter-spacing:-0.04em;color:#0A0A10;margin-bottom:8px}
.page-updated{font-size:13px;color:#9898B0}
.content{max-width:820px;margin:0 auto;padding:56px 24px 80px}
.content h2{font-size:1.2rem;font-weight:700;color:#0A0A10;margin:36px 0 12px;letter-spacing:-0.01em}
.content h2:first-child{margin-top:0}
.content p{font-size:15px;color:#6B6B88;line-height:1.75;margin-bottom:14px}
.content ul{font-size:15px;color:#6B6B88;line-height:1.75;padding-left:22px;margin-bottom:14px}
.content ul li{margin-bottom:6px}
.content a{color:#4F46E5;text-decoration:underline}
.highlight-box{background:#F0F0FF;border:1px solid rgba(79,70,229,0.18);border-radius:12px;padding:18px 22px;margin:20px 0;font-size:14px;color:#32324A}
footer{background:#1A1A26;color:rgba(255,255,255,0.4);padding:32px 24px;text-align:center;font-size:13px}
footer a{color:rgba(129,140,248,0.65);text-decoration:none}
footer nav{display:flex;justify-content:center;gap:20px;flex-wrap:wrap;margin-bottom:12px}
</style>
</head>
<body>
<nav class="nav">
  <a href="/"><span style="width:30px;height:30px;background:#4F46E5;border-radius:8px;display:flex;align-items:center;justify-content:center;color:#fff;font-size:14px">⚡</span> PDFforge</a>
</nav>
<div class="page-hero">
  <div class="page-hero-in">
    <div class="page-tag">{{ tag }}</div>
    <h1 class="page-h">{{ title }}</h1>
    {% if updated %}<div class="page-updated">Last updated: {{ updated }}</div>{% endif %}
  </div>
</div>
<div class="content">
{{ body }}
</div>
<footer>
  <nav>
    <a href="/privacy-policy">Privacy Policy</a>
    <a href="/terms-of-service">Terms of Service</a>
    <a href="/cookie-policy">Cookie Policy</a>
    <a href="/about">About</a>
    <a href="/contact">Contact</a>
  </nav>
  <p>© {{ year }} PDFforge · Secure Cloud PDF Processing · All files automatically deleted after processing</p>
</footer>
</body>
</html>"""


def _render(title, tag, body, meta_desc, updated=None):
    return render_template_string(
        LEGAL_SHELL, title=title, tag=tag, body=body,
        meta_desc=meta_desc, updated=updated, year=YEAR
    )


# ─── PRIVACY POLICY ──────────────────────────────────────────────────────────

@bp.route("/privacy-policy")
def privacy():
    body = """
<h2>Overview</h2>
<p>PDFforge ("we," "us," or "our") is committed to protecting your privacy. This Privacy Policy explains how we handle information when you use our cloud PDF processing platform at pdfforge.io.</p>
<div class="highlight-box"><strong>The short version:</strong> We process your PDF files to perform the operation you request. We do not store your files, sell your data, or require any personal information to use our tools.</div>

<h2>Information We Collect</h2>
<p>PDFforge is designed to collect as little information as possible:</p>
<ul>
<li><strong>No account required:</strong> You do not need to create an account or provide any personal information to use PDFforge.</li>
<li><strong>Uploaded files:</strong> Files you upload are processed in isolated cloud environments and automatically and permanently deleted after processing is complete (within minutes).</li>
<li><strong>Usage analytics:</strong> We collect anonymized, aggregated usage data such as which tools are used most frequently and approximate processing times. IP addresses are one-way hashed and never stored in identifiable form.</li>
<li><strong>Log data:</strong> Standard server logs (IP address, browser type, pages visited, timestamps) are retained for a maximum of 7 days for security monitoring.</li>
</ul>

<h2>How We Use Your Files</h2>
<p>Files you upload to PDFforge are used solely to perform the operation you request (merge, split, compress, etc.). We do not:</p>
<ul>
<li>Store your files after processing is complete</li>
<li>Share your files with any third party</li>
<li>Use your file content for advertising, training AI models, or any other purpose</li>
<li>Allow human access to your uploaded documents</li>
</ul>

<h2>Cookies and Tracking</h2>
<p>PDFforge uses minimal cookies necessary for the platform to function. We may use analytics cookies (such as Google Analytics) to understand how users interact with our platform. You can opt out of analytics tracking using our cookie preferences or browser settings.</p>

<h2>Third-Party Services</h2>
<p>We may use the following third-party services: Google Analytics (web analytics), Sentry (error monitoring). These services have their own privacy policies and may collect standard web data.</p>

<h2>Data Retention</h2>
<p>Uploaded files: deleted immediately after processing (maximum 30 minutes). Anonymized analytics data: retained for up to 24 months. Server logs: retained for 7 days.</p>

<h2>Your Rights</h2>
<p>Because we do not collect personal data tied to your identity, there is no account data to access, correct, or delete. If you have questions about data collected via analytics or logs, contact us at <a href="mailto:privacy@pdfforge.io">privacy@pdfforge.io</a>.</p>

<h2>GDPR Compliance</h2>
<p>PDFforge is designed with GDPR principles in mind: data minimization, purpose limitation, storage limitation, and privacy by design. Our legal basis for processing analytics data is legitimate interest in improving the platform.</p>

<h2>Children's Privacy</h2>
<p>PDFforge is not directed at children under 13. We do not knowingly collect any personal information from children.</p>

<h2>Changes to This Policy</h2>
<p>We may update this Privacy Policy from time to time. Changes will be posted on this page with an updated revision date. Continued use of PDFforge after changes constitutes acceptance.</p>

<h2>Contact</h2>
<p>Questions about this Privacy Policy? Contact us at <a href="mailto:privacy@pdfforge.io">privacy@pdfforge.io</a>.</p>
"""
    return _render("Privacy Policy", "Legal", body,
                   "PDFforge Privacy Policy — how we handle your data and protect your privacy.",
                   updated="January 2025")


# ─── TERMS OF SERVICE ─────────────────────────────────────────────────────────

@bp.route("/terms-of-service")
def terms():
    body = """
<h2>Acceptance of Terms</h2>
<p>By using PDFforge ("Service"), you agree to these Terms of Service. If you do not agree, do not use the Service.</p>

<h2>Description of Service</h2>
<p>PDFforge is a cloud-based PDF processing platform that provides tools for merging, splitting, compressing, rotating, and editing PDF documents. The Service is provided "as is" and "as available."</p>

<h2>Acceptable Use</h2>
<p>You agree to use PDFforge only for lawful purposes. You must not:</p>
<ul>
<li>Upload files that contain illegal content, malware, or material that infringes third-party intellectual property rights</li>
<li>Attempt to circumvent security measures or abuse the Service's infrastructure</li>
<li>Use automated tools to upload files in bulk without prior written permission</li>
<li>Use the Service to process files on behalf of others without their consent</li>
</ul>

<h2>Intellectual Property</h2>
<p>You retain all ownership and intellectual property rights in the files you upload. By uploading files, you grant PDFforge a limited, temporary license to process them solely to perform the requested operation.</p>

<h2>File Processing and Deletion</h2>
<p>PDFforge processes uploaded files in isolated cloud environments. All uploaded files and processed outputs are automatically and permanently deleted within 30 minutes of upload. We do not retain copies of your documents.</p>

<h2>Disclaimer of Warranties</h2>
<p>The Service is provided without warranties of any kind, express or implied. PDFforge does not guarantee that the Service will be uninterrupted, error-free, or that results will meet your specific requirements.</p>

<h2>Limitation of Liability</h2>
<p>PDFforge shall not be liable for any indirect, incidental, special, or consequential damages arising from use of the Service, including loss of data or documents. Our total liability shall not exceed the amount you paid for the Service (which is zero for the free tier).</p>

<h2>Service Availability</h2>
<p>PDFforge strives for 99.9% uptime but does not guarantee continuous availability. We may suspend or discontinue the Service at any time without prior notice.</p>

<h2>Changes to Terms</h2>
<p>We reserve the right to modify these Terms at any time. Continued use of the Service after changes constitutes acceptance of the new Terms.</p>

<h2>Governing Law</h2>
<p>These Terms are governed by applicable law. Any disputes shall be resolved through binding arbitration.</p>

<h2>Contact</h2>
<p>Questions about these Terms? Contact us at <a href="mailto:legal@pdfforge.io">legal@pdfforge.io</a>.</p>
"""
    return _render("Terms of Service", "Legal", body,
                   "PDFforge Terms of Service — rules and guidelines for using our platform.",
                   updated="January 2025")


# ─── COOKIE POLICY ────────────────────────────────────────────────────────────

@bp.route("/cookie-policy")
def cookies():
    body = """
<h2>What Are Cookies</h2>
<p>Cookies are small text files stored on your device when you visit a website. They help websites remember your preferences and understand how you interact with them.</p>

<h2>Cookies We Use</h2>
<p>PDFforge uses minimal cookies:</p>
<ul>
<li><strong>Essential cookies:</strong> Required for the platform to function correctly (e.g., session management). Cannot be disabled.</li>
<li><strong>Analytics cookies:</strong> Help us understand how users interact with PDFforge so we can improve the platform. These are anonymized. You can opt out.</li>
</ul>

<h2>Third-Party Cookies</h2>
<p>We may use Google Analytics which sets its own cookies. Google's cookie policy applies to those cookies. You can opt out of Google Analytics tracking via <a href="https://tools.google.com/dlpage/gaoptout" target="_blank">Google's opt-out tool</a>.</p>

<h2>Managing Cookies</h2>
<p>You can control cookies through your browser settings. Disabling certain cookies may affect platform functionality. Most browsers allow you to block third-party cookies without affecting essential site function.</p>

<h2>Contact</h2>
<p>Questions about cookies? Contact us at <a href="mailto:privacy@pdfforge.io">privacy@pdfforge.io</a>.</p>
"""
    return _render("Cookie Policy", "Legal", body,
                   "PDFforge Cookie Policy — how and why we use cookies on our platform.",
                   updated="January 2025")


# ─── ABOUT ────────────────────────────────────────────────────────────────────

@bp.route("/about")
def about():
    body = """
<h2>What Is PDFforge?</h2>
<p>PDFforge is a professional cloud-based PDF processing platform built to make working with PDF documents fast, simple, and secure. We provide enterprise-grade PDF tools that anyone can use — no account, no software installation, no complexity.</p>

<h2>Our Mission</h2>
<p>We believe powerful document tools should be accessible to everyone. PDFforge is built on the principle that processing a PDF should be as simple as uploading a file and clicking a button — with the speed, reliability, and security that professionals demand.</p>

<h2>What We Build</h2>
<p>Our platform provides visual, intuitive PDF tools including merge, split, compress, rotate, visual page delete, drag-and-drop page reorder, PDF to Word conversion, and image export. AI-powered features including document summarization, Chat with PDF, and smart OCR are in active development.</p>

<h2>Privacy First</h2>
<p>Privacy is foundational to PDFforge. We designed the platform so that no account is ever required, no files are retained after processing, and no personal data is collected unnecessarily. Your documents are yours — we process them and immediately delete them.</p>

<h2>Trusted Worldwide</h2>
<p>PDFforge processes millions of documents for users in 190+ countries — from individual professionals to teams at Fortune 500 companies, law firms, healthcare providers, and government institutions.</p>

<h2>Contact Us</h2>
<p>Questions, feedback, or enterprise inquiries? We'd love to hear from you. Reach us at <a href="mailto:hello@pdfforge.io">hello@pdfforge.io</a>.</p>
"""
    return _render("About PDFforge", "Company", body,
                   "About PDFforge — the professional cloud PDF platform trusted by 50,000+ users worldwide.")


# ─── CONTACT ──────────────────────────────────────────────────────────────────

@bp.route("/contact")
def contact():
    body = """
<h2>Get in Touch</h2>
<p>We'd love to hear from you — whether you have a question, feedback, or an enterprise inquiry.</p>

<div class="highlight-box">
<strong>General inquiries:</strong> <a href="mailto:hello@pdfforge.io">hello@pdfforge.io</a><br/>
<strong>Privacy &amp; data:</strong> <a href="mailto:privacy@pdfforge.io">privacy@pdfforge.io</a><br/>
<strong>Legal:</strong> <a href="mailto:legal@pdfforge.io">legal@pdfforge.io</a><br/>
<strong>Enterprise &amp; API:</strong> <a href="mailto:enterprise@pdfforge.io">enterprise@pdfforge.io</a>
</div>

<h2>Enterprise & API Access</h2>
<p>Looking to integrate PDFforge into your workflow, access higher volume limits, or build a custom integration? Our enterprise tier (coming soon) will offer API access, SLA guarantees, dedicated support, and custom volume pricing. Email <a href="mailto:enterprise@pdfforge.io">enterprise@pdfforge.io</a> to discuss your requirements.</p>

<h2>Bug Reports & Feature Requests</h2>
<p>Found a bug or have a feature idea? Email <a href="mailto:hello@pdfforge.io">hello@pdfforge.io</a> with details. We read every message and prioritize feedback from active users.</p>

<h2>Response Time</h2>
<p>We aim to respond to all inquiries within 1 business day. Enterprise inquiries typically receive a response within a few hours.</p>
"""
    return _render("Contact Us", "Support", body,
                   "Contact PDFforge — get in touch for general questions, enterprise access, or privacy inquiries.")


# ─── BLOG PLACEHOLDER ─────────────────────────────────────────────────────────

@bp.route("/blog")
def blog():
    body = """
<h2>PDFforge Blog</h2>
<p>We're writing guides, tips, and deep-dives on PDF processing, document workflows, OCR, and AI document intelligence. Check back soon — our first articles are coming.</p>

<h2>Topics We'll Cover</h2>
<ul>
<li>How to compress PDF files without losing quality</li>
<li>PDF vs DOCX: which format to use and when</li>
<li>The complete guide to OCR for scanned documents</li>
<li>How AI document intelligence is changing legal workflows</li>
<li>PDF security best practices for businesses</li>
<li>How to reduce PDF file size for email attachments</li>
</ul>

<p>Want to be notified when we publish? Email <a href="mailto:hello@pdfforge.io">hello@pdfforge.io</a> with "Blog Updates" in the subject line.</p>
"""
    return _render("Blog", "Resources", body,
                   "PDFforge Blog — guides and tips on PDF processing, OCR, document workflows, and AI tools.")


# ─── SITEMAP.XML ──────────────────────────────────────────────────────────────

@bp.route("/sitemap.xml")
def sitemap():
    base = "https://pdfforge.io"
    urls = [
        "/", "/merge-pdf", "/split-pdf", "/compress-pdf",
        "/delete-pages", "/reorder-pages", "/pdf-to-word",
        "/ocr-pdf", "/about", "/blog", "/contact",
        "/privacy-policy", "/terms-of-service", "/cookie-policy",
    ]
    today = datetime.now().strftime("%Y-%m-%d")
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n'
    xml += '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    for url in urls:
        priority = "1.0" if url == "/" else ("0.9" if url in ["/merge-pdf","/compress-pdf","/split-pdf"] else "0.7")
        xml += f"  <url><loc>{base}{url}</loc><lastmod>{today}</lastmod><changefreq>weekly</changefreq><priority>{priority}</priority></url>\n"
    xml += "</urlset>"
    return Response(xml, content_type="application/xml")


# ─── ROBOTS.TXT ───────────────────────────────────────────────────────────────

@bp.route("/robots.txt")
def robots():
    content = """User-agent: *
Allow: /
Disallow: /api/
Disallow: /storage/
Disallow: /temp/
Disallow: /admin/

Sitemap: https://pdfforge.io/sitemap.xml
"""
    return Response(content, content_type="text/plain")


@bp.route("/help-center")
def help_center():
    body = """
<h2>Getting Started</h2>
<p>PDFforge requires no account or signup. Simply upload your PDF or images, choose your tool, and download the result. All processing happens in the cloud — nothing to install.</p>

<h2>Visual Page Editors</h2>
<p>Delete Pages, Split PDF, Reorder Pages, and Rotate Pages all feature visual thumbnail editors. After uploading, every page renders as a live thumbnail so you can see exactly what you're working with before applying any changes.</p>
<ul>
<li><strong>Delete Pages:</strong> Click thumbnails to select pages for removal. Selected pages show a "DELETE" badge. Confirm with the Delete button.</li>
<li><strong>Split PDF:</strong> Click to select the pages you want to extract into a new document.</li>
<li><strong>Reorder Pages:</strong> Drag thumbnail cards into your desired sequence, then click Apply.</li>
<li><strong>Rotate Pages:</strong> Hover over any page thumbnail to reveal rotation controls. Apply individual or batch rotations.</li>
</ul>

<h2>PDF Compression</h2>
<p>PDFforge uses real image resampling — not just metadata stripping — to compress PDFs. Choose your level:</p>
<ul>
<li><strong>Low:</strong> Gentle compression, best quality preservation. Good for archiving.</li>
<li><strong>Medium:</strong> Balanced compression. Recommended for most uses (email, web upload).</li>
<li><strong>High:</strong> Maximum compression. Images converted to grayscale for smallest file size.</li>
</ul>

<h2>Merging PDFs</h2>
<p>Upload multiple PDF files and drag to reorder them before merging. The sequence you see in the file list is the sequence in the merged output. Up to 20 files, 50 MB each.</p>

<h2>Images to PDF</h2>
<p>Upload multiple images (JPG, PNG, WebP, BMP, TIFF, GIF), drag to reorder, then configure page size, orientation, and margins before converting. All images are combined into a single PDF.</p>

<h2>File Size Limits</h2>
<ul>
<li>PDF tools: up to 50 MB per file</li>
<li>Merge: up to 20 files, 50 MB each</li>
<li>Images to PDF: up to 40 images, 50 MB each</li>
</ul>

<h2>Privacy & Security</h2>
<p>All files are processed in isolated cloud environments. Files are permanently deleted from our infrastructure immediately after you download your result. No account is required, and no personal data is collected.</p>

<h2>Contact</h2>
<p>Have a question not answered here? Email us at <a href="mailto:hello@pdfforge.io">hello@pdfforge.io</a>.</p>
"""
    return _render("Help Center", "Support", body,
                   "PDFforge Help Center — how to use our PDF tools, compression guide, and FAQ.")
