"""In-app notifications. Respect each member's notification preferences."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from ..models import Membership, Notification
from ..permissions import CAPABILITIES

KIND_PREF = {"approval": "approvals", "assignment": "assignments", "overdue": "overdue", "emergency": "overdue",
             "info": "in_app"}


def _wanted(m: Membership, kind: str) -> bool:
    prefs = m.notification_prefs or {}
    return bool(prefs.get("in_app", True)) and bool(prefs.get(KIND_PREF.get(kind, "in_app"), True))


def notify_user(db: Session, org_id: int, user_id: int, kind: str, title: str, body: str = "", link: str = "",
                dedupe_key: str | None = None) -> bool:
    m = db.scalar(select(Membership).where(Membership.user_id == user_id, Membership.org_id == org_id,
                                           Membership.status == "active"))
    if m is None or not _wanted(m, kind):
        return False
    if dedupe_key and db.scalar(select(Notification.id).where(Notification.user_id == user_id,
                                                              Notification.dedupe_key == dedupe_key)):
        return False
    db.add(Notification(org_id=org_id, user_id=user_id, kind=kind, title=title, body=body, link=link,
                        dedupe_key=dedupe_key))
    return True


def notify_capability(db: Session, org_id: int, capability: str, kind: str, title: str, body: str = "",
                      link: str = "", exclude_user_id: int | None = None, dedupe_key: str | None = None,
                      property_id: int | None = None) -> int:
    """Notify members whose role holds the capability. When property_id is given, members restricted to other
    properties are skipped, so a notification never reveals a record they cannot open."""
    from ..models import MembershipProperty
    roles = CAPABILITIES[capability]
    members = db.scalars(select(Membership).where(Membership.org_id == org_id, Membership.status == "active",
                                                  Membership.role.in_(roles))).all()
    n = 0
    for m in members:
        if m.user_id == exclude_user_id:
            continue
        if property_id is not None:
            allowed = set(db.scalars(select(MembershipProperty.property_id).where(
                MembershipProperty.membership_id == m.id)).all())
            if allowed and property_id not in allowed:
                continue
        n += notify_user(db, org_id, m.user_id, kind, title, body, link, dedupe_key)
    return n
