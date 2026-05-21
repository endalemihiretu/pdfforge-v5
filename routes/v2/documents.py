"""
routes/v2/documents.py
New v2 API endpoints for persistent document intelligence.
These are ADDITIVE — existing /api/* routes are unchanged.

New endpoints:
  POST   /api/v2/upload              Upload + persist PDF, dispatch AI pipeline
  GET    /api/v2/documents           List documents for session
  GET    /api/v2/documents/<id>      Get document detail + jobs
  DELETE /api/v2/documents/<id>      GDPR delete
  GET    /api/v2/documents/<id>/status  Job status poll
  POST   /api/v2/search              Semantic search across indexed documents
  POST   /api/v2/chat                AI chat with PDF context (local model)
  POST   /api/v2/ocr                 Advanced OCR (PaddleOCR)
  POST   /api/v2/classify            AI document classification
  POST   /api/v2/extract             AI structured field extraction
  POST   /api/v2/convert/scanned     Scanned PDF → DOCX (advanced)
  GET    /api/v2/stats               Platform stats
"""
import os
import io
import json
import logging
from flask import Blueprint, request, jsonify, send_file

from middleware.validate import validate_single_pdf
from utils.files import safe_filename, get_upload_path, schedule_cleanup

logger = logging.getLogger(__name__)
bp = Blueprint("v2", __name__, url_prefix="/api/v2")


# ─── Upload + persist ─────────────────────────────────────────────────────────

@bp.route("/upload", methods=["POST"])
@validate_single_pdf
def upload_document():
    """
    Upload PDF → persist → dispatch AI pipeline.
    Returns document_id for status polling.
    """
    from services.document_service import create_document_record, dispatch_ai_pipeline
    import pdfplumber

    file = request.files["file"]
    data = file.read()

    # Create DB record + store file
    record = create_document_record(data, file.filename)
    doc_id = record["document_id"]

    # Quick native text extraction (for docs that don't need OCR)
    text = ""
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            pages_text = [p.extract_text() or "" for p in pdf.pages]
            text = "\n\n".join(pages_text)
            page_count = len(pdf.pages)
        # Update page count
        from models import db, Document
        doc = Document.query.get(doc_id)
        if doc:
            doc.page_count = page_count
            db.session.commit()
    except Exception as e:
        logger.warning("Native text extraction failed: %s", e)
        page_count = None

    # Dispatch async pipeline (OCR if no text, AI + embeddings)
    dispatch_ai_pipeline(doc_id, text, record.get("storage_key", ""))

    return jsonify({
        "document_id": doc_id,
        "session_id":  record["session_id"],
        "page_count":  page_count,
        "has_text":    bool(text.strip()),
        "deduplicated": record.get("deduplicated", False),
        "status":      "processing",
        "message":     "Document uploaded. AI processing in background.",
    }), 202


# ─── List documents ───────────────────────────────────────────────────────────

@bp.route("/documents", methods=["GET"])
def list_documents():
    from services.document_service import get_session_documents
    sid  = (request.headers.get("X-Session-Id")
            or request.cookies.get("pf_session")
            or request.args.get("session_id", ""))
    if not sid:
        return jsonify({"documents": [], "message": "No session ID provided"}), 200
    docs = get_session_documents(sid)
    return jsonify({"documents": docs, "count": len(docs)})


# ─── Document detail ──────────────────────────────────────────────────────────

@bp.route("/documents/<doc_id>", methods=["GET"])
def get_document(doc_id: str):
    from services.document_service import get_document, get_document_jobs
    doc = get_document(doc_id)
    if not doc:
        return jsonify({"error": "Document not found"}), 404
    jobs = get_document_jobs(doc_id)
    return jsonify({"document": doc, "jobs": jobs})


# ─── Job status poll ──────────────────────────────────────────────────────────

@bp.route("/documents/<doc_id>/status", methods=["GET"])
def document_status(doc_id: str):
    from models import Document, ProcessingJob
    doc = Document.query.get(doc_id)
    if not doc:
        return jsonify({"error": "Not found"}), 404

    jobs = (ProcessingJob.query
            .filter_by(document_id=doc_id)
            .order_by(ProcessingJob.queued_at.desc())
            .all())

    return jsonify({
        "document_id": doc_id,
        "status":      doc.status.value if doc.status else "unknown",
        "jobs":        [j.to_dict() for j in jobs],
        "ready":       doc.status and doc.status.value == "ready",
        "has_summary": bool(doc.ai_summary),
        "has_text":    bool(doc.ocr_text),
    })


# ─── GDPR delete ──────────────────────────────────────────────────────────────

@bp.route("/documents/<doc_id>", methods=["DELETE"])
def delete_document(doc_id: str):
    from models import db, Document
    from datetime import datetime, timezone
    from embeddings.embed_service import remove_document_vectors

    doc = Document.query.get(doc_id)
    if not doc:
        return jsonify({"error": "Not found"}), 404

    # Wipe content fields (GDPR erasure)
    doc.ocr_text              = None
    doc.ai_summary            = None
    doc.extracted_entities    = None
    doc.ai_keywords           = None
    doc.gdpr_deleted_at       = datetime.now(timezone.utc)
    db.session.commit()

    # Remove embeddings
    try:
        remove_document_vectors(doc_id)
    except Exception:
        pass

    # Remove from storage
    if doc.storage_key:
        try:
            from services.storage_service import delete_file
            delete_file(doc.storage_key)
        except Exception:
            pass

    return jsonify({"deleted": True, "document_id": doc_id})


# ─── Semantic search ──────────────────────────────────────────────────────────

@bp.route("/search", methods=["POST"])
def semantic_search():
    """
    Search across all indexed documents.
    Body: {query, top_k?, session_id?, document_id?}
    """
    from embeddings.embed_service import semantic_search as _search

    body  = request.get_json(silent=True) or {}
    query = body.get("query", "").strip()
    if not query:
        return jsonify({"error": "Provide 'query' field"}), 400

    top_k      = min(int(body.get("top_k", 10)), 50)
    filter_doc = body.get("document_id")

    try:
        results = _search(query, top_k=top_k, filter_doc_id=filter_doc)
        return jsonify({"query": query, "results": results, "count": len(results)})
    except Exception as e:
        logger.error("Search failed: %s", e)
        return jsonify({"error": "Search unavailable", "detail": str(e)}), 503


# ─── AI Chat ──────────────────────────────────────────────────────────────────

@bp.route("/chat", methods=["POST"])
def ai_chat():
    """
    Local AI chat with document context.
    Body: {question, document_id?, history?}
    Falls back to OpenAI if OPENAI_API_KEY is set.
    """
    body     = request.get_json(silent=True) or {}
    question = body.get("question", "").strip()
    doc_id   = body.get("document_id")
    history  = body.get("history", [])

    if not question:
        return jsonify({"error": "Provide 'question' field"}), 400

    # Get document context
    context = ""
    if doc_id:
        from models import Document
        doc = Document.query.get(doc_id)
        if doc and doc.ocr_text:
            context = doc.ocr_text[:8000]
        elif doc and doc.ai_summary:
            context = doc.ai_summary
        else:
            # Use semantic search to find relevant chunks
            try:
                from embeddings.embed_service import semantic_search
                results = semantic_search(question, top_k=5, filter_doc_id=doc_id)
                context = "\n\n".join(r.get("text", "") for r in results)
            except Exception:
                pass

    # Try local AI first (no API cost)
    if context or not os.environ.get("OPENAI_API_KEY"):
        reply = _local_chat(question, context, history)
    else:
        try:
            from services.ai_service import chat_with_pdf, assistant_chat
            # OpenAI path
            if doc_id:
                from models import Document
                import tempfile
                doc = Document.query.get(doc_id)
                if doc and doc.storage_key:
                    from services.storage_service import get_storage
                    pdf_bytes = get_storage().download(doc.storage_key) if hasattr(get_storage(), 'download') else None
                    if pdf_bytes:
                        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                            tmp.write(pdf_bytes)
                            reply = chat_with_pdf(tmp.name, question, history)
                    else:
                        reply = _local_chat(question, context, history)
                else:
                    reply = _local_chat(question, context, history)
            else:
                reply = assistant_chat(question, history)
        except Exception as e:
            logger.warning("OpenAI chat failed, using local: %s", e)
            reply = _local_chat(question, context, history)

    return jsonify({
        "reply":       reply,
        "model":       "local" if not os.environ.get("OPENAI_API_KEY") else "openai",
        "document_id": doc_id,
    })


def _local_chat(question: str, context: str, history: list) -> str:
    """
    Simple local Q&A using sentence-transformers + extractive approach.
    If transformers summarizer is available, uses generative answer.
    """
    if not context:
        return ("I'm PDFforge's AI assistant. Upload a PDF document first, "
                "then I can answer questions about its content.")

    # Find most relevant chunks from context
    try:
        from embeddings.embed_service import embed_texts
        import numpy as np
        # Split context into sentences
        import re
        sentences = re.split(r'(?<=[.!?])\s+', context)
        sentences = [s.strip() for s in sentences if len(s.strip()) > 20][:50]

        if len(sentences) > 1:
            q_vec   = embed_texts([question])[0]
            s_vecs  = embed_texts(sentences)
            scores  = s_vecs @ q_vec
            top_idx = np.argsort(scores)[::-1][:5]
            relevant = " ".join(sentences[i] for i in sorted(top_idx))
        else:
            relevant = context[:2000]

        # Try generative answer with local model
        try:
            from ai.local_ai import _get_summarizer
            summarizer = _get_summarizer()
            prompt = f"Question: {question}\n\nContext: {relevant}\n\nAnswer:"
            result = summarizer(prompt[:1024], max_length=150, min_length=20, do_sample=False)
            answer = result[0]["summary_text"]
            return answer if len(answer) > 20 else relevant[:500]
        except Exception:
            # Pure extractive fallback
            return f"Based on the document: {relevant[:500]}"

    except Exception:
        # Last resort: return first 500 chars of context
        return f"From the document: {context[:500]}"


# ─── Advanced OCR ────────────────────────────────────────────────────────────

@bp.route("/ocr", methods=["POST"])
@validate_single_pdf
def advanced_ocr():
    """
    Advanced OCR using PaddleOCR + preprocessing.
    Returns full text + per-page results + tables if detected.
    """
    from ocr.advanced_ocr import ocr_pdf_full

    file  = request.files["file"]
    data  = file.read()
    lang  = request.form.get("lang")
    tables = request.form.get("tables", "false").lower() == "true"

    try:
        result = ocr_pdf_full(data, extract_tables=tables, lang=lang)
        return jsonify({
            "text":           result["text"],
            "page_count":     result["page_count"],
            "language":       result["language"],
            "has_native_text": result["has_native_text"],
            "tables":         result.get("tables", []),
            "word_count":     len(result["text"].split()),
        })
    except Exception as e:
        logger.error("Advanced OCR failed: %s", e)
        return jsonify({"error": f"OCR failed: {e}"}), 500


# ─── Classification ───────────────────────────────────────────────────────────

@bp.route("/classify", methods=["POST"])
@validate_single_pdf
def classify_document():
    """AI document classification — local model, no API key needed."""
    from ai.local_ai import classify_document as _classify
    import pdfplumber

    file = request.files["file"]
    data = file.read()

    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            text = "\n".join(p.extract_text() or "" for p in pdf.pages[:5])
    except Exception:
        text = ""

    if not text.strip():
        from ocr.advanced_ocr import ocr_pdf_full
        result = ocr_pdf_full(data)
        text   = result["text"]

    cls = _classify(text)
    return jsonify({
        "classification": cls["classification"],
        "confidence":     cls["confidence"],
        "all_scores":     cls["all_scores"],
    })


# ─── Extraction ───────────────────────────────────────────────────────────────

@bp.route("/extract", methods=["POST"])
@validate_single_pdf
def extract_fields():
    """Extract structured fields: emails, dates, totals, names, etc."""
    from ai.local_ai import extract_structured_fields, extract_entities, extract_keywords
    import pdfplumber

    file   = request.files["file"]
    data   = file.read()
    fmt    = request.form.get("format", "json")

    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            text = "\n".join(p.extract_text() or "" for p in pdf.pages)
    except Exception:
        text = ""

    if not text.strip():
        from ocr.advanced_ocr import ocr_pdf_full
        text = ocr_pdf_full(data)["text"]

    fields    = extract_structured_fields(text)
    entities  = extract_entities(text)
    keywords  = extract_keywords(text, top_n=10)
    fields.update(entities)
    fields["keywords"] = keywords

    if fmt == "csv":
        import csv
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["field", "value"])
        for k, v in fields.items():
            if isinstance(v, list):
                for item in v:
                    writer.writerow([k, item])
            else:
                writer.writerow([k, v])
        buf.seek(0)
        return send_file(
            io.BytesIO(buf.read().encode()),
            mimetype="text/csv",
            as_attachment=True,
            download_name="extracted_fields.csv",
        )

    return jsonify({"fields": fields, "text_length": len(text)})


# ─── Scanned PDF → DOCX ──────────────────────────────────────────────────────

@bp.route("/convert/scanned", methods=["POST"])
@validate_single_pdf
def convert_scanned():
    """
    Enterprise scanned PDF → DOCX conversion.
    Uses PaddleOCR + PP-Structure for table preservation.
    """
    from ocr.pdf_to_docx import convert_scanned_pdf_to_docx

    file   = request.files["file"]
    data   = file.read()
    lang   = request.form.get("lang")
    tables = request.form.get("tables", "true").lower() == "true"

    try:
        result = convert_scanned_pdf_to_docx(data, extract_tables=tables, lang=lang)
    except Exception as e:
        logger.error("Scanned conversion failed: %s", e)
        return jsonify({"error": f"Conversion failed: {e}"}), 500

    stem = os.path.splitext(file.filename)[0]
    return send_file(
        io.BytesIO(result["docx_bytes"]),
        mimetype  = "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        as_attachment = True,
        download_name = f"{stem}_converted.docx",
        headers = {
            "X-Pages":        str(result["page_count"]),
            "X-Tables-Found": str(result["tables_found"]),
            "X-OCR-Used":     str(result["ocr_used"]).lower(),
            "X-Language":     result.get("language", "unknown"),
        },
    )


# ─── Platform stats ───────────────────────────────────────────────────────────

@bp.route("/stats", methods=["GET"])
def platform_stats():
    """Platform-level stats for admin / monitoring."""
    try:
        from models import Document, ProcessingJob, DocStatus
        from sqlalchemy import func
        from models import db

        total_docs   = db.session.query(func.count(Document.id)).scalar() or 0
        ready_docs   = db.session.query(func.count(Document.id))\
                         .filter_by(status=DocStatus.READY).scalar() or 0
        total_bytes  = db.session.query(func.sum(Document.file_size_bytes)).scalar() or 0
        pending_jobs = db.session.query(func.count(ProcessingJob.id))\
                         .filter(ProcessingJob.status.in_(["queued","running"])).scalar() or 0

        from embeddings.embed_service import get_faiss_index
        vector_count = get_faiss_index().total_vectors
    except Exception:
        total_docs = ready_docs = total_bytes = pending_jobs = vector_count = 0

    return jsonify({
        "documents":   {"total": total_docs, "ready": ready_docs},
        "storage_mb":  round(total_bytes / 1024 / 1024, 2),
        "jobs_pending": pending_jobs,
        "vectors_indexed": vector_count,
    })
