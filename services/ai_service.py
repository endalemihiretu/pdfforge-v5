"""
services/ai_service.py
AI features — LOCAL FIRST, OpenAI optional fallback.

All functions work without any API key.
If OPENAI_API_KEY is set in .env, OpenAI is used for higher quality results.
Otherwise, local HuggingFace models handle everything.

Local models used (auto-downloaded on first use):
  Summarization  : sshleifer/distilbart-cnn-12-6  (~300 MB)
  Classification : facebook/bart-large-mnli       (~1.6 GB, lazy-loaded)
  NER            : dslim/bert-base-NER             (~400 MB)
  Embeddings     : all-MiniLM-L6-v2               (~90 MB)
"""

import os
import json
import pdfplumber

# ── Determine AI mode ─────────────────────────────────────────────────────────
_OPENAI_KEY   = os.environ.get("OPENAI_API_KEY", "").strip()
USE_OPENAI    = bool(_OPENAI_KEY) and os.environ.get("FORCE_LOCAL_AI", "0") != "1"
_openai_client = None


def _get_openai():
    global _openai_client
    if _openai_client is None:
        from openai import OpenAI
        _openai_client = OpenAI(api_key=_OPENAI_KEY)
    return _openai_client


# ── Text extraction (shared) ──────────────────────────────────────────────────

def _extract_text(pdf_path: str) -> tuple[str, int]:
    """Extract text from PDF. Returns (full_text, page_count)."""
    pages_text = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                pages_text.append(page.extract_text() or "")
    except Exception:
        pass

    # If no text found, try Tesseract OCR on first few pages
    if not any(t.strip() for t in pages_text):
        try:
            from ocr.advanced_ocr import ocr_pdf_full
            with open(pdf_path, "rb") as f:
                pdf_bytes = f.read()
            result = ocr_pdf_full(pdf_bytes)
            pages_text = result.get("page_texts", [])
        except Exception:
            pass

    full_text = "\n\n".join(pages_text)
    return full_text[:80000], len(pages_text)


# ── OpenAI helper ─────────────────────────────────────────────────────────────

def _openai_chat(system: str, user: str,
                 model: str = "gpt-4o-mini", json_mode: bool = False) -> str:
    client = _get_openai()
    kwargs = dict(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user",   "content": user},
        ],
        max_tokens=2048,
        temperature=0.3,
    )
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    resp = client.chat.completions.create(**kwargs)
    return resp.choices[0].message.content.strip()


# ─── STRUCTURE RECONSTRUCTION (used by convert_service for PDF→Word) ─────────

def reconstruct_structure(raw_text: str) -> str:
    """
    Clean and restructure raw PDF text into proper Markdown.
    Uses OpenAI if available, otherwise returns cleaned text directly.
    """
    if USE_OPENAI:
        system = (
            "You are a document formatting expert. "
            "Given raw text extracted from a PDF, reformat it into clean Markdown. "
            "Detect and mark headings (# ## ###), bullet lists, numbered lists, and paragraphs. "
            "Do NOT add content — only restructure. Remove page numbers, headers/footers. "
            "Return ONLY the reformatted Markdown."
        )
        return _openai_chat(system, raw_text, model="gpt-4o", json_mode=False)

    # Local fallback: basic cleanup
    import re
    lines = raw_text.split("\n")
    cleaned = []
    for line in lines:
        line = line.strip()
        if not line:
            cleaned.append("")
            continue
        # Heuristic heading detection
        if line.isupper() and 5 < len(line) < 80:
            cleaned.append(f"## {line.title()}")
        elif re.match(r"^\d+\.\s+[A-Z]", line) and len(line) < 80:
            cleaned.append(f"### {line}")
        else:
            cleaned.append(line)
    return "\n".join(cleaned)


# ─── SUMMARIZE ────────────────────────────────────────────────────────────────

def summarize_pdf(pdf_path: str) -> dict:
    """Return a structured summary. Local AI by default, OpenAI if available."""
    text, pages = _extract_text(pdf_path)
    if not text.strip():
        return {"success": False, "error": "Could not extract text from this PDF.", "pages": pages}

    if USE_OPENAI:
        system = (
            "You are a document analyst. Summarize the document concisely. "
            'Return JSON: {"title": str, "summary": str, "key_points": [str], "document_type": str}'
        )
        result = _openai_chat(system, text, json_mode=True)
        try:
            data = json.loads(result)
        except Exception:
            data = {"summary": result, "key_points": [], "document_type": "Unknown"}
        data["pages"]   = pages
        data["success"] = True
        data["model"]   = "openai-gpt-4o-mini"
        return data

    # ── Local AI ──────────────────────────────────────────────────────────────
    from ai.local_ai import summarize_text, extract_keywords, classify_document

    summary      = summarize_text(text)
    key_points   = extract_keywords(text, top_n=6)
    cls          = classify_document(text)

    return {
        "success":       True,
        "title":         os.path.basename(pdf_path),
        "summary":       summary,
        "key_points":    key_points,
        "document_type": cls.get("classification", "general"),
        "pages":         pages,
        "model":         "local-distilbart (no API key needed)",
    }


# ─── KEYWORD EXTRACTION ───────────────────────────────────────────────────────

def extract_keywords(pdf_path: str) -> dict:
    """Extract keywords, topics and entities. Always local."""
    text, pages = _extract_text(pdf_path)
    if not text.strip():
        return {"success": False, "error": "No text found", "pages": pages}

    if USE_OPENAI:
        system = (
            "Extract the most important keywords, terms, and topics from this document. "
            'Return JSON: {"keywords": [str], "topics": [str], "entities": [str]}'
        )
        result = _openai_chat(system, text, json_mode=True)
        try:
            data = json.loads(result)
        except Exception:
            data = {"keywords": [], "topics": [], "entities": []}
        data["pages"]   = pages
        data["success"] = True
        return data

    from ai.local_ai import extract_keywords as _kw, extract_entities
    keywords = _kw(text, top_n=15)
    entities = extract_entities(text)
    return {
        "success":  True,
        "keywords": keywords,
        "topics":   keywords[:5],
        "entities": (entities.get("persons", []) +
                     entities.get("organizations", []) +
                     entities.get("locations", []))[:10],
        "pages":    pages,
        "model":    "local-tfidf+bert",
    }


# ─── INVOICE EXTRACTION ───────────────────────────────────────────────────────

def extract_invoice(pdf_path: str) -> dict:
    """Parse invoice fields. Local regex+NER by default."""
    text, pages = _extract_text(pdf_path)
    if not text.strip():
        return {"success": False, "error": "No text found"}

    if USE_OPENAI:
        system = (
            "You are an invoice parsing expert. Extract all invoice data from this text. "
            "Return JSON with these fields (use null if not found): "
            '{"vendor": str, "invoice_no": str, "date": str, "due_date": str, '
            '"total": number, "currency": str, "tax": number, '
            '"line_items": [{"description": str, "qty": number, "unit_price": number, "amount": number}]}'
        )
        result = _openai_chat(system, text, json_mode=True)
        try:
            data = json.loads(result)
        except Exception:
            data = {"error": "Could not parse invoice", "raw": result}
        data["success"] = True
        return data

    # Local: regex + NER
    from ai.local_ai import extract_structured_fields, extract_entities
    fields   = extract_structured_fields(text)
    entities = extract_entities(text)

    return {
        "success":        True,
        "vendor":         entities.get("organizations", [None])[0],
        "invoice_no":     fields.get("invoice_numbers", [None])[0],
        "date":           fields.get("dates", [None])[0],
        "due_date":       fields.get("dates", [None])[1] if len(fields.get("dates", [])) > 1 else None,
        "total":          fields.get("totals", [None])[0],
        "currency":       None,
        "emails":         fields.get("emails", []),
        "phones":         fields.get("phones", []),
        "all_dates":      fields.get("dates", []),
        "all_totals":     fields.get("totals", []),
        "model":          "local-regex+bert",
        "pages":          pages,
    }


# ─── CHAT WITH PDF ────────────────────────────────────────────────────────────

def chat_with_pdf(pdf_path: str, question: str, history: list) -> str:
    """Answer questions about a PDF. Local model by default."""
    text, pages = _extract_text(pdf_path)

    if USE_OPENAI:
        client = _get_openai()
        system = (
            f"You are a helpful assistant. Answer questions about this document "
            f"({pages} pages).\n\nDocument content:\n{text[:40000]}\n\n"
            "Answer clearly and cite relevant parts when possible."
        )
        messages = [{"role": "system", "content": system}]
        messages.extend(history[-10:])
        messages.append({"role": "user", "content": question})
        resp = client.chat.completions.create(
            model="gpt-4o-mini", messages=messages, max_tokens=1024, temperature=0.5
        )
        return resp.choices[0].message.content.strip()

    # Local: semantic retrieval + extractive answer
    return _local_qa(question, text, history)


def _local_qa(question: str, context: str, history: list) -> str:
    """Local question answering via semantic search + summarization."""
    if not context.strip():
        return ("I couldn't extract text from this PDF. "
                "It may be a scanned document — try the Advanced OCR tool first.")
    try:
        import re
        import numpy as np
        from embeddings.embed_service import embed_texts

        # Split into sentences and find most relevant ones
        sentences = re.split(r"(?<=[.!?])\s+", context)
        sentences = [s.strip() for s in sentences if len(s.strip()) > 20][:100]

        if len(sentences) > 1:
            q_vec   = embed_texts([question])[0]
            s_vecs  = embed_texts(sentences[:50])  # cap at 50 for speed
            scores  = s_vecs @ q_vec
            top_idx = np.argsort(scores)[::-1][:6]
            relevant = " ".join(sentences[i] for i in sorted(top_idx))
        else:
            relevant = context[:2000]

        # Try generative answer
        try:
            from ai.local_ai import _get_summarizer
            summarizer = _get_summarizer()
            prompt = f"Question: {question}\n\nContext: {relevant[:1500]}\n\nAnswer:"
            result = summarizer(prompt, max_length=200, min_length=20, do_sample=False)
            answer = result[0]["summary_text"]
            if len(answer) > 20:
                return answer
        except Exception:
            pass

        return f"Based on the document:\n\n{relevant[:600]}"

    except Exception:
        return f"From the document:\n\n{context[:500]}"


# ─── GENERAL ASSISTANT CHAT (no PDF) ────────────────────────────────────────

def assistant_chat(question: str, history: list) -> str:
    """General assistant for PDF tool questions."""
    if USE_OPENAI:
        client = _get_openai()
        system = (
            "You are a helpful assistant for PDFforge, a PDF processing platform. "
            "Help users with: merging, splitting, compressing, converting PDFs to Word or images, "
            "rotating, deleting pages, reordering, OCR, and AI analysis. "
            "Be concise and friendly."
        )
        messages = [{"role": "system", "content": system}]
        messages.extend(history[-10:])
        messages.append({"role": "user", "content": question})
        resp = client.chat.completions.create(
            model="gpt-4o-mini", messages=messages, max_tokens=512, temperature=0.6
        )
        return resp.choices[0].message.content.strip()

    # Local: rule-based helpful responses for common PDF questions
    q = question.lower()
    if any(w in q for w in ["merge", "combine", "join"]):
        return "Use the **Merge PDFs** tool — drag multiple PDFs and they'll be combined into one file."
    if any(w in q for w in ["split", "extract page", "separate"]):
        return "Use the **Split PDF** tool — enter the page numbers you want to extract."
    if any(w in q for w in ["compress", "reduce size", "smaller"]):
        return "Use the **Compress PDF** tool — choose Low/Medium/High compression level."
    if any(w in q for w in ["word", "docx", "editable"]):
        return "Use **PDF to Word** for text PDFs, or **Scanned PDF→Word** for scanned documents with tables."
    if any(w in q for w in ["ocr", "scanned", "image pdf"]):
        return "Use the **Advanced OCR** tool — it uses PaddleOCR with deskew and table detection."
    if any(w in q for w in ["summarize", "summary"]):
        return "Use the **AI Summarize** tool — upload your PDF and get a summary with key points."
    if any(w in q for w in ["classify", "type", "what kind"]):
        return "Use the **AI Classify** tool — it detects if your document is an invoice, contract, resume, etc."
    if any(w in q for w in ["extract", "email", "date", "total", "invoice"]):
        return "Use the **AI Extract Fields** tool — extracts emails, dates, totals, names and invoice numbers."

    return (
        "I'm PDFforge's AI assistant. I can help you with:\n\n"
        "• **Merge / Split / Compress** PDFs\n"
        "• **Convert** to Word or Images\n"
        "• **OCR** scanned documents (PaddleOCR)\n"
        "• **AI Summarize** — get a summary with key points\n"
        "• **AI Classify** — detect document type\n"
        "• **AI Extract** — pull out emails, dates, totals\n"
        "• **AI Chat** — ask questions about a specific PDF\n\n"
        "Upload a PDF to get started, or ask me anything!"
    )


# ─── BLANK PAGE DETECTION ─────────────────────────────────────────────────────

def detect_blank_pages(pdf_path: str) -> list[dict]:
    """Detect blank pages. Pure heuristic — no AI call needed."""
    results = []
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            text       = (page.extract_text() or "").strip()
            char_count = len(text.replace(" ", "").replace("\n", ""))
            is_blank   = char_count < 10
            results.append({
                "page":       i,
                "is_blank":   is_blank,
                "confidence": 95 if is_blank else (60 if char_count < 50 else 5),
                "char_count": char_count,
                "reason":     (
                    "No text content detected" if is_blank else
                    "Very sparse content"      if char_count < 50 else
                    "Page contains content"
                ),
            })
    return results


# ─── COMPRESSION SUGGESTION ──────────────────────────────────────────────────

def suggest_compression(pdf_path: str, file_size_bytes: int) -> dict:
    """Heuristic compression suggestion. No AI call."""
    try:
        text, pages = _extract_text(pdf_path)
        avg_chars   = len(text) / max(pages, 1)
        size_kb     = file_size_bytes // 1024
        if avg_chars > 1500:
            level, reason, expected = "high",   "Text-heavy document — safe to compress aggressively", "60-75%"
        elif avg_chars > 500:
            level, reason, expected = "medium", "Mixed content — balanced compression recommended",     "40-60%"
        else:
            level, reason, expected = "low",    "Image/graphic-heavy — preserve quality",               "15-30%"
        return {"level": level, "reason": reason, "expected_reduction": expected,
                "file_size_kb": size_kb, "success": True}
    except Exception:
        return {"level": "medium", "reason": "Default recommendation",
                "expected_reduction": "40-60%", "success": True}
