"""Photo / document uploads. Validated by content, stored outside the web root, served only to signed-in members."""
from __future__ import annotations

import hashlib
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import config, ratelimit
from .. import schemas as s
from ..db import get_db
from ..deps import Ctx, get_owned, log, require
from ..models import Attachment, MaintenanceRequest, Property, Unit, WorkOrder, utcnow
from ..storage import UploadRejected, get_storage, new_key, safe_filename, sniff

router = APIRouter(prefix="/api", tags=["attachments"])
ENTITY_MODEL = {"property": Property, "unit": Unit, "request": MaintenanceRequest, "work_order": WorkOrder}


@router.post("/attachments", status_code=201)
async def upload(entity_type: Literal["property", "unit", "request", "work_order"] = Form(...), entity_id: int = Form(...),
                 kind: Literal["photo", "document", "completion_evidence"] = Form("photo"),
                 file: UploadFile = File(...), ctx: Ctx = Depends(require("attachment.write")),
                 db: Session = Depends(get_db),
                 _rl=Depends(ratelimit.limiter("upload", "UPLOAD_RATE_LIMIT_PER_MINUTE"))):
    get_owned(db, ENTITY_MODEL[entity_type], entity_id, ctx, entity_type.replace("_", " ").title())
    data = await file.read(config.MAX_UPLOAD_BYTES + 1)
    name = safe_filename(file.filename or "file")
    try:
        ctype = sniff(data, name)
    except UploadRejected as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e))
    key = new_key(ctx.org_id, ctype)
    get_storage().save(key, data)
    a = Attachment(org_id=ctx.org_id, entity_type=entity_type, entity_id=entity_id, kind=kind, original_filename=name,
                   storage_key=key, content_type=ctype, size_bytes=len(data),
                   sha256=hashlib.sha256(data).hexdigest(), uploaded_by_id=ctx.user.id)
    db.add(a)
    db.flush()
    log(db, ctx, "attachment.uploaded", entity_type, entity_id, f"Uploaded {name}")
    db.commit()
    return s.attachment_out(db.get(Attachment, a.id))


@router.get("/attachments")
def list_attachments(entity_type: Literal["property", "unit", "request", "work_order"], entity_id: int,
                     ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    get_owned(db, ENTITY_MODEL[entity_type], entity_id, ctx)
    rows = db.scalars(select(Attachment).where(
        Attachment.org_id == ctx.org_id, Attachment.entity_type == entity_type, Attachment.entity_id == entity_id,
        Attachment.deleted_at.is_(None)).options(selectinload(Attachment.uploaded_by)).order_by(Attachment.id)).all()
    return [s.attachment_out(a) for a in rows]


def _owned_attachment(db: Session, aid: int, ctx: Ctx) -> Attachment:
    a = get_owned(db, Attachment, aid, ctx, "Attachment")
    if a.deleted_at:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Attachment not found")
    return a


@router.get("/attachments/{aid}/download")
def download(aid: int, ctx: Ctx = Depends(require("records.view")), db: Session = Depends(get_db)):
    a = _owned_attachment(db, aid, ctx)
    try:
        data = get_storage().read(a.storage_key)
    except (FileNotFoundError, ValueError):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The stored file is missing")
    disposition = "inline" if a.content_type.startswith("image/") else "attachment"
    return Response(data, media_type=a.content_type, headers={
        "Content-Disposition": f'{disposition}; filename="{a.original_filename}"',
        "X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=300",
        "Content-Security-Policy": "default-src 'none'; sandbox"})


@router.delete("/attachments/{aid}", status_code=204)
def delete(aid: int, ctx: Ctx = Depends(require("attachment.delete")), db: Session = Depends(get_db)):
    a = _owned_attachment(db, aid, ctx)
    a.deleted_at = utcnow()  # soft delete: the file stays on disk for audit/recovery
    log(db, ctx, "attachment.deleted", a.entity_type, a.entity_id, f"Removed {a.original_filename}")
    db.commit()
