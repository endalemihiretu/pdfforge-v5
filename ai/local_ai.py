"""
ai/local_ai.py
Local AI pipeline — CPU-optimized, no OpenAI dependency.

Models used (all auto-downloaded on first run, ~2GB total):
  Summarization : facebook/bart-large-cnn  (or sshleifer/distilbart-cnn-12-6 for lower RAM)
  Classification: zero-shot via facebook/bart-large-mnli
  NER extraction: dslim/bert-base-NER

Designed for: Intel i7 8th gen, 16GB RAM, no GPU.
Chunking keeps peak RAM under 2GB.
"""
from __future__ import annotations
import os
import re
import logging
import threading
from functools import lru_cache
from typing import Optional

logger = logging.getLogger(__name__)

# ── Model names (override via env vars for lighter alternatives) ──────────────
SUMMARIZER_MODEL   = os.environ.get("SUMMARIZER_MODEL",    "sshleifer/distilbart-cnn-12-6")
CLASSIFIER_MODEL   = os.environ.get("CLASSIFIER_MODEL",    "facebook/bart-large-mnli")
NER_MODEL          = os.environ.get("NER_MODEL",           "dslim/bert-base-NER")
MAX_SUMMARY_TOKENS = int(os.environ.get("MAX_SUMMARY_TOKENS", "150"))
CHUNK_SIZE_CHARS   = int(os.environ.get("CHUNK_SIZE_CHARS",  "3000"))

_model_lock = threading.Lock()


# ─── Lazy-loaded pipeline cache ───────────────────────────────────────────────

@lru_cache(maxsize=1)
def _get_summarizer():
    from transformers import pipeline
    logger.info("Loading summarizer: %s", SUMMARIZER_MODEL)
    return pipeline(
        "summarization",
        model=SUMMARIZER_MODEL,
        device=-1,          # CPU
        truncation=True,
    )


@lru_cache(maxsize=1)
def _get_classifier():
    from transformers import pipeline
    logger.info("Loading zero-shot classifier: %s", CLASSIFIER_MODEL)
    return pipeline(
        "zero-shot-classification",
        model=CLASSIFIER_MODEL,
        device=-1,
    )


@lru_cache(maxsize=1)
def _get_ner():
    from transformers import pipeline
    logger.info("Loading NER: %s", NER_MODEL)
    return pipeline(
        "ner",
        model=NER_MODEL,
        aggregation_strategy="simple",
        device=-1,
    )


# ─── Text chunking ────────────────────────────────────────────────────────────

def chunk_text(text: str, chunk_size: int = CHUNK_SIZE_CHARS,
               overlap: int = 200) -> list[str]:
    """
    Split text into overlapping chunks for large-document processing.
    Tries to split on sentence boundaries.
    """
    text = text.strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        # Try to end on a sentence boundary
        if end < len(text):
            for sep in (". ", ".\n", "\n\n", "\n"):
                pos = text.rfind(sep, start + chunk_size // 2, end)
                if pos != -1:
                    end = pos + len(sep)
                    break
        chunks.append(text[start:end].strip())
        start = end - overlap   # overlap window
    return [c for c in chunks if len(c) > 50]


# ─── Summarization ────────────────────────────────────────────────────────────

def summarize_text(text: str) -> str:
    """
    Summarize arbitrary text using local BART model.
    Handles large documents via map-reduce chunking.
    """
    if not text or len(text.strip()) < 100:
        return "Document is too short to summarize."

    summarizer = _get_summarizer()
    chunks = chunk_text(text, chunk_size=CHUNK_SIZE_CHARS)

    chunk_summaries: list[str] = []
    for i, chunk in enumerate(chunks[:12]):    # cap at 12 chunks ~36k chars
        logger.debug("Summarizing chunk %d/%d", i + 1, len(chunks))
        try:
            result = summarizer(
                chunk,
                max_length=MAX_SUMMARY_TOKENS,
                min_length=30,
                do_sample=False,
            )
            chunk_summaries.append(result[0]["summary_text"])
        except Exception as e:
            logger.warning("Chunk %d summarization failed: %s", i, e)

    if not chunk_summaries:
        return "Could not generate summary."

    # If single chunk, return directly; otherwise do a second-pass summary
    if len(chunk_summaries) == 1:
        return chunk_summaries[0]

    combined = " ".join(chunk_summaries)
    if len(combined) > CHUNK_SIZE_CHARS:
        try:
            result = summarizer(combined[:CHUNK_SIZE_CHARS],
                                max_length=MAX_SUMMARY_TOKENS * 2,
                                min_length=60,
                                do_sample=False)
            return result[0]["summary_text"]
        except Exception:
            pass
    return combined


# ─── Classification ───────────────────────────────────────────────────────────

CLASSIFICATION_LABELS = [
    "invoice", "contract", "resume", "legal document",
    "bank statement", "medical document", "report", "general document",
]

_CLASS_MAP = {
    "invoice":          "invoice",
    "contract":         "contract",
    "resume":           "resume",
    "legal document":   "legal",
    "bank statement":   "bank_statement",
    "medical document": "medical",
    "report":           "report",
    "general document": "general",
}


def classify_document(text: str) -> dict:
    """
    Zero-shot classify document into predefined categories.
    Returns {classification, confidence, all_scores}.
    """
    if not text or len(text.strip()) < 50:
        return {"classification": "unknown", "confidence": 0.0, "all_scores": {}}

    classifier = _get_classifier()
    sample     = text[:2000]   # first 2k chars is usually enough for classification

    try:
        result = classifier(sample, CLASSIFICATION_LABELS, multi_label=False)
        top_label = result["labels"][0]
        top_score = result["scores"][0]

        return {
            "classification": _CLASS_MAP.get(top_label, "general"),
            "confidence":     round(float(top_score), 4),
            "all_scores":     {
                _CLASS_MAP.get(lbl, lbl): round(float(sc), 4)
                for lbl, sc in zip(result["labels"], result["scores"])
            },
        }
    except Exception as e:
        logger.error("Classification failed: %s", e)
        return {"classification": "unknown", "confidence": 0.0, "all_scores": {}}


# ─── Named Entity Recognition ─────────────────────────────────────────────────

def extract_entities(text: str) -> dict:
    """
    Extract named entities (persons, organizations, locations, misc).
    Returns {persons, organizations, locations, dates, misc}.
    """
    if not text or len(text.strip()) < 20:
        return {}

    ner = _get_ner()
    sample = text[:5000]    # NER on first 5k chars

    try:
        results = ner(sample)
        entities: dict[str, list[str]] = {
            "persons":       [],
            "organizations": [],
            "locations":     [],
            "misc":          [],
        }
        seen: set[str] = set()

        for ent in results:
            word = ent.get("word", "").strip()
            if not word or word in seen or len(word) < 2:
                continue
            seen.add(word)
            group = ent.get("entity_group", "").upper()
            if "PER" in group:
                entities["persons"].append(word)
            elif "ORG" in group:
                entities["organizations"].append(word)
            elif "LOC" in group or "GPE" in group:
                entities["locations"].append(word)
            else:
                entities["misc"].append(word)

        return {k: v for k, v in entities.items() if v}
    except Exception as e:
        logger.error("NER failed: %s", e)
        return {}


# ─── Regex-based extraction (no model required, CPU-free) ─────────────────────

def extract_structured_fields(text: str) -> dict:
    """
    Regex extraction of common structured fields:
    emails, phone numbers, dates, invoice numbers, totals, URLs.
    """
    fields: dict = {}

    # Emails
    emails = list(set(re.findall(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}", text)))
    if emails:
        fields["emails"] = emails[:20]

    # Phone numbers
    phones = list(set(re.findall(
        r"(?:\+?\d{1,3}[\s\-.]?)?\(?\d{3}\)?[\s\-.]?\d{3}[\s\-.]?\d{4}", text
    )))
    if phones:
        fields["phones"] = [p.strip() for p in phones[:10]]

    # Dates
    dates = list(set(re.findall(
        r"\b(?:\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4}|"
        r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4}|"
        r"\d{4}[/\-\.]\d{1,2}[/\-\.]\d{1,2})\b",
        text, re.IGNORECASE
    )))
    if dates:
        fields["dates"] = dates[:20]

    # Invoice numbers
    inv_nos = re.findall(
        r"(?:invoice|inv|invoice\s*#?|no\.?)\s*[:#]?\s*([A-Z0-9\-]{4,20})",
        text, re.IGNORECASE
    )
    if inv_nos:
        fields["invoice_numbers"] = list(set(inv_nos))[:5]

    # Currency totals
    totals = re.findall(
        r"(?:total|amount|subtotal|grand total)[^\d$€£]*[$€£]?\s*(\d[\d,]+\.?\d{0,2})",
        text, re.IGNORECASE
    )
    if totals:
        fields["totals"] = list(set(totals))[:5]

    # URLs
    urls = re.findall(r"https?://[^\s\"'<>]{5,}", text)
    if urls:
        fields["urls"] = list(set(urls))[:10]

    return fields


# ─── Keyword extraction (TF-IDF, no model) ────────────────────────────────────

def extract_keywords(text: str, top_n: int = 15) -> list[str]:
    """Simple TF-IDF keyword extraction without any model."""
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        import numpy as np
        tfidf = TfidfVectorizer(
            max_features=500,
            stop_words="english",
            ngram_range=(1, 2),
        )
        tfidf.fit([text])
        scores = np.array(tfidf.transform([text]).sum(axis=0)).flatten()
        features = tfidf.get_feature_names_out()
        top_idx = scores.argsort()[::-1][:top_n]
        return [features[i] for i in top_idx if scores[i] > 0]
    except Exception as e:
        logger.warning("Keyword extraction failed: %s", e)
        # Fallback: simple word frequency
        words = re.findall(r"\b[a-zA-Z]{4,}\b", text.lower())
        freq  = {}
        for w in words:
            freq[w] = freq.get(w, 0) + 1
        stopwords = {"that","this","with","from","have","been","will","also","more","than","into"}
        freq = {k: v for k, v in freq.items() if k not in stopwords}
        return sorted(freq, key=freq.get, reverse=True)[:top_n]


# ─── Full document pipeline ───────────────────────────────────────────────────

def run_full_ai_pipeline(text: str) -> dict:
    """
    Run all local AI steps on extracted document text.
    Returns a dict suitable for persisting to the Document model.
    Called by background Celery tasks — not on the hot path.
    """
    if not text or len(text.strip()) < 50:
        return {"error": "Insufficient text for AI analysis"}

    logger.info("Running local AI pipeline on %d chars", len(text))

    result: dict = {}

    # 1. Keywords (fast, regex-based)
    result["ai_keywords"] = extract_keywords(text)

    # 2. Structured fields (regex, instant)
    result["extracted_entities"] = extract_structured_fields(text)

    # 3. NER (BERT, ~0.5s on CPU for 5k chars)
    ner_ents = extract_entities(text)
    result["extracted_entities"].update(ner_ents)

    # 4. Classification (~1s on CPU)
    cls = classify_document(text)
    result["classification"]    = cls["classification"]
    result["class_confidence"]  = cls["confidence"]
    result["class_all_scores"]  = cls["all_scores"]

    # 5. Summarization (slowest, ~5-30s CPU depending on length)
    result["ai_summary"] = summarize_text(text)

    return result
