"""Knowledge assistant: document management and cited retrieval. Org-scoped; property documents follow property access."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import embeddings, ratelimit
from ..db import get_db
from ..deps import Ctx, log, require
from ..models import KnowledgeChunk, KnowledgeDocument, Property, utcnow
from ..scope import assert_allowed, forbid_if_restricted, is_restricted, scope_of
from ..services import knowledge as kb

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


def _out(d: KnowledgeDocument) -> dict:
    return {"id": d.id, "title": d.title, "filename": d.filename, "file_type": d.file_type, "page_count": d.page_count, "extraction_note": d.extraction_note, "resident_visible": d.resident_visible, "size_bytes": d.size_bytes, "chunk_count": d.chunk_count,
            "property_id": d.property_id, "uploaded_by": d.uploaded_by.name if d.uploaded_by else None, "created_at": d.created_at.isoformat()}


@router.get("/documents")
def documents(ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    rows = db.scalars(select(KnowledgeDocument).where(*kb.visible_docs_clause(db, ctx)).order_by(KnowledgeDocument.id.desc()).limit(500)).all()
    return {"items": [_out(d) for d in rows], "limits": {"max_mb": 5, "types": ["pdf", "txt", "md", "csv", "docx"], "pdf": "text-based PDFs up to 300 pages; scanned PDFs are reported, not OCRed"}}


@router.post("/documents", status_code=201)
async def upload(file: UploadFile = File(...), title: str = Form("", max_length=200), property_id: Optional[int] = Form(None), resident_visible: bool = Form(False),
                 ctx: Ctx = Depends(require("knowledge.manage")), db: Session = Depends(get_db), _rl=Depends(ratelimit.limiter("upload", "UPLOAD_RATE_LIMIT_PER_MINUTE"))):
    if property_id is None:
        forbid_if_restricted(db, ctx, "add a document for the whole organization")
    else:
        p = db.get(Property, property_id)
        if not p or p.org_id != ctx.org_id:
            raise HTTPException(404, "Property not found")
        assert_allowed(db, ctx, p, "Property")
    data = await file.read(kb.MAX_BYTES + 1)
    name = (file.filename or "document").replace("\\", "/").rsplit("/", 1)[-1][:255]
    try:
        pages, ext, note, page_count = kb.extract(name, data, file.content_type or "")
    except kb.Rejected as e:
        raise HTTPException(422, str(e))
    parts = kb.chunk_pages(pages)
    d = KnowledgeDocument(page_count=page_count, extraction_note=note, resident_visible=resident_visible, org_id=ctx.org_id, property_id=property_id, title=(title.strip() or name.rsplit(".", 1)[0])[:200], filename=name, file_type=ext,
                          size_bytes=len(data), chunk_count=len(parts), uploaded_by_id=ctx.user.id)
    d.chunks = [KnowledgeChunk(org_id=ctx.org_id, ordinal=i, text=t, page=pg) for i, (pg, t) in enumerate(parts)]
    embed_note = ""
    if embeddings.enabled():
        try:
            for c, v in zip(d.chunks, embeddings.embed([c.text for c in d.chunks])):
                c.embedding, c.embedding_model = v, embeddings.status()["model"]
        except embeddings.EmbeddingError as e:
            embed_note = f"Added, but meaning-based indexing failed ({e.code}). Keyword search works; re-index later."
    db.add(d)
    db.flush()
    log(db, ctx, "knowledge.uploaded", "knowledge_document", d.id, f"Added knowledge document '{d.title}' ({len(parts)} passages)")
    db.commit()
    db.refresh(d)
    return _out(d) | {"embedding_note": embed_note}


@router.delete("/documents/{did}", status_code=204)
def delete(did: int, ctx: Ctx = Depends(require("knowledge.manage")), db: Session = Depends(get_db)):
    d = db.get(KnowledgeDocument, did)
    if not d or d.org_id != ctx.org_id or d.deleted_at or (d.property_id is None and is_restricted(db, ctx)) or (d.property_id is not None and (sc := scope_of(db, ctx)) is not None and d.property_id not in sc):
        raise HTTPException(404, "Document not found")
    for c in list(d.chunks):
        db.delete(c)
    d.deleted_at = utcnow()
    d.chunk_count = 0
    log(db, ctx, "knowledge.deleted", "knowledge_document", d.id, f"Removed knowledge document '{d.title}'")
    db.commit()


class SearchIn(BaseModel):
    question: str = Field(min_length=3, max_length=300)


@router.post("/search")
def search(body: SearchIn, ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db), _rl=Depends(ratelimit.limiter("ai", "AI_RATE_LIMIT_PER_MINUTE"))):
    out = kb.search(db, ctx, body.question)
    log(db, ctx, "knowledge.searched", "knowledge", None, f"Knowledge search returned {len(out['results'])} passage(s)")  # the question text is not logged
    db.commit()
    return out


@router.post("/reindex")
def reindex(ctx: Ctx = Depends(require("knowledge.manage")), db: Session = Depends(get_db)):
    forbid_if_restricted(db, ctx, "re-index the whole knowledge base")
    try:
        out = kb.reindex(db, ctx.org_id, kb.visible_docs_clause(db, ctx))
    except embeddings.EmbeddingError as e:
        raise HTTPException(409, {"code": e.code, "message": e.message})
    log(db, ctx, "knowledge.reindexed", "knowledge", None, f"Embedded {out['embedded']} passage(s)")
    db.commit()
    return out | {"provider": embeddings.status()}
