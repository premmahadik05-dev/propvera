"""Shared helpers: pagination and LIKE escaping."""
from __future__ import annotations

from fastapi import Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session


class PageParams:
    def __init__(self, page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200)):
        self.page, self.page_size = page, page_size


def paginate(db: Session, stmt, pp: PageParams, options=()):
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = db.scalars(stmt.options(*options).offset((pp.page - 1) * pp.page_size).limit(pp.page_size)).unique().all()
    return total, rows


def like(q: str) -> str:
    q = q.strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{q}%"


def page_out(items: list, total: int, pp: PageParams) -> dict:
    return {"items": items, "total": total, "page": pp.page, "page_size": pp.page_size}
