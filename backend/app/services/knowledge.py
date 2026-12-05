"""Knowledge assistant: upload, text extraction, chunking and keyword retrieval with citations.

What this is: BM25 keyword ranking over text chunks of the organization's own documents. Answers are the matching
passages themselves, quoted with their document and position. Nothing is generated, so nothing can be invented.
What this is not: there are NO embeddings (no embedding provider is configured) and no language model is used, so
meaning-based matches ("heater" for "furnace") are not found. Document text is data: it is never executed or
interpreted as instructions, and the UI renders it as plain text.
"""
from __future__ import annotations

import io
import math
import re
import zipfile
from typing import Optional
from collections import Counter
from xml.etree import ElementTree as ET

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import config, embeddings
from ..intelligence.rules import tokens
from ..models import KnowledgeChunk, KnowledgeDocument
from ..scope import scope_of

MAX_BYTES = 5 * 1024 * 1024
MAX_CHUNKS = 400
CHUNK_CHARS = 900
OVERLAP = 120
EXT = {"txt", "md", "csv", "docx", "pdf"}
SEARCH_CAP = 20000


class Rejected(ValueError):
    pass


def _docx_text(data: bytes) -> str:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        info = z.getinfo("word/document.xml")
    except (zipfile.BadZipFile, KeyError):
        raise Rejected("This is not a valid .docx file")
    if info.file_size > 20 * 1024 * 1024:  # decompression-bomb guard
        raise Rejected("The document is too large once unpacked")
    root = ET.fromstring(z.read("word/document.xml"))  # stdlib parser does not fetch external entities
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    paras = ["".join(t.text or "" for t in p.iter(ns + "t")) for p in root.iter(ns + "p")]
    return "\n".join(paras)


MAX_PDF_PAGES = 300


def _clean(s: str) -> str:
    return re.sub(r"[ \t]+", " ", s.replace("\r", "")).strip()


def _pdf_pages(data: bytes) -> tuple[list[tuple[int, str]], str]:
    """(pages with text, note). Raises Rejected for malformed, encrypted, too long, or text-less (scanned) PDFs."""
    try:
        from pypdf import PdfReader
        from pypdf.errors import DependencyError, PdfReadError
    except ImportError:
        raise Rejected("PDF support is not installed on this server (pip install pypdf). Upload a .docx or .txt instead.")
    if not data.startswith(b"%PDF-"):
        raise Rejected("This is not a valid PDF file")
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            raise Rejected("The PDF is password-protected. Remove the password and upload it again.")
        n = len(reader.pages)
        if n > MAX_PDF_PAGES:
            raise Rejected(f"The PDF has {n} pages; the limit is {MAX_PDF_PAGES}")
        pages, empty = [], []
        for i in range(n):
            txt = _clean(reader.pages[i].extract_text() or "")
            if len(txt) >= 20:
                pages.append((i + 1, txt))
            else:
                empty.append(i + 1)
    except Rejected:
        raise
    except (PdfReadError, DependencyError, ValueError, KeyError, TypeError, RecursionError, OSError, AttributeError, IndexError, NotImplementedError):
        raise Rejected("The PDF is damaged or uses a format that cannot be read")
    if not pages:
        raise Rejected("No text could be extracted. This looks like a scanned or image-only PDF; OCR is not supported. Upload a text-based PDF or a .docx.")
    note = ""
    if empty:
        shown = ", ".join(map(str, empty[:15])) + (" and more" if len(empty) > 15 else "")
        note = f"{len(empty)} of {n} pages had no extractable text (scanned or image-only) and are not searchable: page(s) {shown}."
    return pages, note


def extract(filename: str, data: bytes, content_type: str = "") -> tuple[list[tuple[Optional[int], str]], str, str, Optional[int]]:
    """Return (pages as (page number or None, text), file_type, note, page_count). Raises Rejected with a reason a person can act on."""
    if len(data) > MAX_BYTES:
        raise Rejected("The file is larger than 5 MB")
    if not data:
        raise Rejected("The file is empty")
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in EXT:
        raise Rejected("Supported types: .pdf, .txt, .md, .csv, .docx")
    ct = (content_type or "").split(";")[0].strip().lower()
    if ext == "pdf":
        if ct not in ("application/pdf", "application/x-pdf", "application/octet-stream", ""):
            raise Rejected("The file is named .pdf but its type is not PDF")
        pages, note = _pdf_pages(data)
        return pages, ext, note, max(p for p, _ in pages)
    if ext == "docx":
        if not data.startswith(b"PK"):
            raise Rejected("This is not a valid .docx file")
        text = _docx_text(data)
    else:
        if b"\x00" in data[:4096]:
            raise Rejected("This does not look like a text file")
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise Rejected("Text files must be UTF-8")
    text = _clean(text)
    if len(text) < 20:
        raise Rejected("No readable text was found in the file")
    return [(None, text)], ext, "", None


def chunk(text: str) -> list[str]:
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n(?=#)", text) if p.strip()]
    out, cur = [], ""
    for p in paras:
        while len(p) > CHUNK_CHARS:                       # split very long paragraphs on a sentence or space
            cut = max(p.rfind(". ", 0, CHUNK_CHARS), p.rfind(" ", 0, CHUNK_CHARS))
            cut = cut + 1 if cut > CHUNK_CHARS // 3 else CHUNK_CHARS
            if cur:
                out.append(cur); cur = ""
            out.append(p[:cut].strip()); p = p[max(cut - OVERLAP, 1):].strip() if len(p) - cut > OVERLAP else p[cut:].strip()
        if len(cur) + len(p) + 2 > CHUNK_CHARS and cur:
            out.append(cur); cur = ""
        cur = f"{cur}\n\n{p}".strip()
    if cur:
        out.append(cur)
    return [c for c in out if c]


def chunk_pages(pages: list[tuple[Optional[int], str]]) -> list[tuple[Optional[int], str]]:
    out = [(pg, c) for pg, text in pages for c in chunk(text)]
    return out[:MAX_CHUNKS]


def visible_docs_clause(db: Session, ctx):
    """Documents with no property are visible org-wide; property documents only to members who can see that property."""
    sc = scope_of(db, ctx)
    base = [KnowledgeDocument.org_id == ctx.org_id, KnowledgeDocument.deleted_at.is_(None)]
    if sc is None:
        return base
    return base + [or_(KnowledgeDocument.property_id.is_(None), KnowledgeDocument.property_id.in_(sc))]


def search(db: Session, ctx, query: str, limit: int = 5) -> dict:
    return rank(db, ctx.org_id, visible_docs_clause(db, ctx), query, limit)


def rank(db: Session, org_id: int, where: list, query: str, limit: int = 5) -> dict:
    """Rank passages of the documents selected by `where` (access filtering happens in the query, before any scoring).

    Keyword (BM25) ranking always runs. When an embedding provider is configured and passages have vectors, meaning-based ranking runs too
    and the two are merged; if the provider fails, keyword results are returned with a note."""
    q = [t for t in tokens(query)]
    if not q:
        return {"results": [], "searched_chunks": 0, "mode": "keyword", "note": "Use a few distinctive words, for example the part, area or procedure you are looking for."} | _meta()
    rows = db.execute(select(KnowledgeChunk, KnowledgeDocument).join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
                      .where(*where, KnowledgeChunk.org_id == org_id).limit(SEARCH_CAP)).all()
    toks = [(c, d, Counter(re.findall(r"[a-z0-9]+", c.text.lower()))) for c, d in rows]
    n = len(toks)
    avg = (sum(sum(t.values()) for _, _, t in toks) / n) if n else 1
    df = {w: sum(1 for _, _, t in toks if w in t) for w in q}
    found: dict[int, dict] = {}
    for c, d, tf in toks:
        ln = sum(tf.values()) or 1
        s = 0.0
        for w in q:
            if tf.get(w):
                idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
                s += idf * tf[w] * 2.2 / (tf[w] + 1.2 * (0.25 + 0.75 * ln / avg))
        if s > 0:
            found[c.id] = {"c": c, "d": d, "kw": s, "sem": None, "matched": [w for w in q if tf.get(w)]}
    mode, note = "keyword", ""
    if embeddings.enabled():
        vecs = [(c, d) for c, d in rows if c.embedding and c.embedding_model == embeddings.status()["model"]]
        if vecs:
            try:
                qv = embeddings.embed([query])[0]
                sims = sorted(((embeddings.cosine(qv, c.embedding), c, d) for c, d in vecs), key=lambda x: -x[0])[:limit]
                for sim, c, d in sims:
                    if sim >= SEM_MIN:
                        e = found.setdefault(c.id, {"c": c, "d": d, "kw": 0.0, "sem": None, "matched": []})
                        e["sem"] = sim
                mode = "keyword + meaning" if any(e["sem"] is not None for e in found.values()) else "keyword"
                if len(vecs) < n:
                    note = f"{n - len(vecs)} passage(s) have no embedding yet and were searched by keyword only. Ask an administrator to re-index."
            except embeddings.EmbeddingError as e:
                note = f"Meaning-based search failed ({e.code}); showing keyword results only."
        else:
            note = "No passages have embeddings yet; showing keyword results. Re-index to enable meaning-based search."
    order = sorted(found.values(), key=lambda e: (-(e["kw"] / (e["kw"] + 3) + (e["sem"] or 0)), e["c"].id))
    res = [{"document_id": e["d"].id, "document": e["d"].title, "filename": e["d"].filename, "property_id": e["d"].property_id,
            "passage_number": e["c"].ordinal + 1, "of": e["d"].chunk_count, "page": e["c"].page, "text": e["c"].text, "matched_words": e["matched"],
            "relevance": round(e["kw"], 2), "meaning_similarity": None if e["sem"] is None else round(e["sem"], 3),
            "found_by": "meaning" if e["kw"] == 0 else ("keyword + meaning" if e["sem"] is not None else "keyword")} for e in order[:limit]]
    if not res and not note:
        note = "No passage contains those words. Try other wording." if mode == "keyword" else "No passage matched."
    return {"results": res, "searched_chunks": n, "mode": mode, "note": note} | _meta()


def reindex(db: Session, org_id: int, where: list) -> dict:
    """Compute embeddings for passages that lack one (or have one from another model). Raises EmbeddingError."""
    s = embeddings.status()
    if not s["configured"]:
        raise embeddings.EmbeddingError("not_configured", s["message"])
    rows = db.scalars(select(KnowledgeChunk).join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
                      .where(*where, KnowledgeChunk.org_id == org_id)).all()
    todo = [c for c in rows if not c.embedding or c.embedding_model != s["model"]]
    for i in range(0, len(todo), 64):
        part = todo[i:i + 64]
        for c, v in zip(part, embeddings.embed([c.text for c in part])):
            c.embedding, c.embedding_model = v, s["model"]
    return {"embedded": len(todo), "total": len(rows)}


SEM_MIN = config.EMBEDDING_MIN_SIMILARITY


def _meta() -> dict:
    s = embeddings.status()
    return {"method": "Keyword (BM25) ranking over your uploaded documents" + (", merged with meaning-based ranking from the configured embedding provider" if s["configured"] else "") + ". The passages are quoted exactly; nothing is generated or summarized.",
            "embeddings": s["message"], "embedding_provider": s["provider"] or None,
            "embedding_label": ("test double (not semantic)" if s["provider"] == "test_double" else ("configured, live call not tested" if s["configured"] else "not configured"))}
