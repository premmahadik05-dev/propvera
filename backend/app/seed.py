"""Fictional demo data for LOCAL demonstrations. Every name, address, phone and email is made up.

  python -m app.seed            seeds an EMPTY database only
  python -m app.seed --reset    wipes the LOCAL SQLite database first (refused for any other database)

Passwords are never hardcoded: a random one is generated per run (or taken from PROPVERA_DEMO_PASSWORD),
printed once and saved to data/demo_credentials.txt (git-ignored). Refuses to run when PROPVERA_ENV=production.
Seeded requests carry no fake AI output; run AI on them once ANTHROPIC_API_KEY is configured.
"""
from __future__ import annotations

import os
import secrets
import sys
from datetime import timedelta

from sqlalchemy import func, select

from . import config
from .db import Base, SessionLocal, engine, init_db
from .models import (ActivityLog, Approval, Communication, MaintenanceRequest, Membership, Notification, Organization,
                     OrganizationSettings, Property, RequestEvent, Tenant, Unit, User, Vendor, VendorTrade, WorkOrder,
                     WorkOrderEvent, utcnow)
from .security import hash_password

DOMAIN = "maple-demo.example.com"  # example.com is reserved for documentation: no real mailbox
ROLES_DEMO = [("owner", "Olivia Owner"), ("admin", "Adam Admin"), ("property_manager", "Priya Manager"),
              ("maintenance_coordinator", "Marco Coordinator"), ("staff", "Sam Staff")]
EMAILS = {role: f"{role.replace('_', '-')}@{DOMAIN}" for role, _ in ROLES_DEMO}
OTHER_ORG_EMAIL = "owner@harbor-demo.example.com"


def seed(reset: bool = False) -> dict | None:
    if config.IS_PRODUCTION:
        raise SystemExit("Refusing to seed demo data when PROPVERA_ENV=production.")
    if reset:
        if not config.DATABASE_URL.startswith("sqlite"):
            raise SystemExit("--reset is only allowed for the local SQLite database.")
        Base.metadata.drop_all(engine)
        with engine.begin() as c:
            c.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    init_db()
    db = SessionLocal()
    try:
        if db.scalar(select(func.count()).select_from(Organization)):
            return None
        password = os.getenv("PROPVERA_DEMO_PASSWORD") or (secrets.token_urlsafe(9) + "-Aa1")
        pw = hash_password(password)
        now = utcnow()

        def mk_org(name, threshold):
            o = Organization(name=name)
            db.add(o)
            db.flush()
            db.add(OrganizationSettings(org_id=o.id, approval_threshold_cents=threshold))
            return o
        org, other = mk_org("Maple Ridge Property Co. (Demo)", 50000), mk_org("Harbor Lane Rentals (Demo)", 100000)
        users = {}
        for role, name in ROLES_DEMO:
            u = User(email=EMAILS[role], name=name, password_hash=pw)
            db.add(u)
            db.flush()
            db.add(Membership(user_id=u.id, org_id=org.id, role=role))
            users[role] = u
        o2 = User(email=OTHER_ORG_EMAIL, name="Hana Harbor", password_hash=pw)
        db.add(o2)
        db.flush()
        db.add(Membership(user_id=o2.id, org_id=other.id, role="owner"))
        mgr, coord = users["property_manager"], users["maintenance_coordinator"]

        def prop(o, name, addr, city, region, zipc, ptype="apartment_building"):
            p = Property(org_id=o.id, name=name, address_line1=addr, city=city, region=region, postal_code=zipc,
                         property_type=ptype)
            db.add(p)
            db.flush()
            return p
        p1 = prop(org, "Maple Court", "100 Example Street", "Springfield", "IL", "62701")
        p2 = prop(org, "Birch Lane Townhomes", "20 Sample Avenue", "Springfield", "IL", "62702", "townhome")
        p3 = prop(org, "Cedar Flats", "7 Demo Road", "Shelbyville", "IL", "62565")
        hp = prop(other, "Harbor House", "1 Fictional Wharf", "Portland", "OR", "97201")

        def unit(o, p, num, occ="vacant", beds=1, utype="apartment"):
            u = Unit(org_id=o.id, property_id=p.id, unit_number=num, occupancy_status=occ, bedrooms=beds,
                     unit_type=utype)
            db.add(u)
            db.flush()
            return u
        units = {n: unit(org, p1, n, "occupied", b) for n, b in (("101", 1), ("102", 2), ("201", 1), ("202", 2), ("301", 3))}
        units["B1"], units["B2"] = unit(org, p2, "B1", "occupied", 3, "townhome"), unit(org, p2, "B2", "vacant", 3, "townhome")
        units["C1"], units["C2"], units["C3"] = (unit(org, p3, "C1", "occupied", 1), unit(org, p3, "C2", "occupied", 2),
                                                 unit(org, p3, "C3", "unavailable", 1))
        hu = unit(other, hp, "H1", "occupied")

        def tenant(o, u, name, tag):
            t = Tenant(org_id=o.id, unit_id=u.id, full_name=name, email=f"{tag}@tenant-demo.example.com",
                       phone="555-0100", status="active", move_in_date=now - timedelta(days=400))
            db.add(t)
            db.flush()
            return t
        tn = {k: tenant(org, units[k], n, n.split()[0].lower() + k.lower()) for k, n in
              (("101", "Alex Rivera"), ("102", "Jordan Lee"), ("201", "Casey Morgan"), ("202", "Riley Chen"),
               ("301", "Taylor Brooks"), ("B1", "Morgan Patel"), ("C1", "Jamie Foster"), ("C2", "Drew Ellis"))}
        tenant(other, hu, "Harper Quinn", "harper")

        def vendor(o, name, trades, contact):
            v = Vendor(org_id=o.id, name=name, contact_name=contact, email=f"office@{name.split()[0].lower()}-demo.example.com",
                       phone="555-0150", service_areas="Springfield, Shelbyville")
            db.add(v)
            db.flush()
            for t in trades:
                db.add(VendorTrade(vendor_id=v.id, trade=t))
            return v
        v_plumb = vendor(org, "Aqua Pros Plumbing", ["plumber"], "Pat Aqua")
        v_elec = vendor(org, "Bright Spark Electric", ["electrician"], "Sparky Bright")
        v_hvac = vendor(org, "Comfort Air HVAC", ["hvac_technician"], "Cory Air")
        v_hand = vendor(org, "Dependable Handyman", ["handyman", "painter", "general_contractor"], "Dee Hand")
        vendor(org, "Evergreen Pest Control", ["pest_control"], "Eve Green")
        vendor(other, "Harbor Plumbing", ["plumber"], "Hal Pipe")

        def req(u, t, title, desc, status, cat=None, pri=None, days_ago=0, due_in=None, source="phone", entry=False):
            r = MaintenanceRequest(org_id=org.id, unit_id=units[u].id, tenant_id=tn[t].id if t else None, title=title,
                                   description=desc, source=source, entry_permission=entry, status=status, category=cat,
                                   priority=pri, created_by_id=coord.id, created_at=now - timedelta(days=days_ago),
                                   due_date=(now + timedelta(hours=due_in)) if due_in is not None else None)
            if cat:
                r.reviewed_by_id, r.reviewed_at = mgr.id, now - timedelta(days=max(days_ago - 0.1, 0))
            db.add(r)
            db.flush()
            db.add(RequestEvent(org_id=org.id, request_id=r.id, kind="created", body="Request logged via " + source,
                                to_status="new", actor_id=coord.id, created_at=r.created_at))
            if status != "new":
                db.add(RequestEvent(org_id=org.id, request_id=r.id, kind="status", from_status="new", to_status=status,
                                    actor_id=mgr.id, body="Demo data"))
            return r

        def wo(r, status, vendor=None, cost=None, instr=""):
            w = WorkOrder(org_id=org.id, request_id=r.id, vendor_id=vendor.id if vendor else None, status=status,
                          instructions=instr, estimated_cost_cents=cost, created_by_id=coord.id)
            db.add(w)
            db.flush()
            db.add(WorkOrderEvent(org_id=org.id, work_order_id=w.id, to_status=status, actor_id=coord.id,
                                  note="Demo data"))
            return w
        req("101", "101", "Kitchen faucet dripping constantly", "The kitchen faucet drips all day and wastes water.", "new", days_ago=0.2)
        req("102", "102", "Smell of gas near the stove", "I can smell gas near the stove since this morning. Not sure if it is the stove.", "new", days_ago=0.1, source="phone")
        r3 = req("201", "201", "No heat in bedroom", "The bedroom radiator is cold but the living room is fine.", "under_review", days_ago=1)
        r4 = req("202", "202", "Bathroom outlet sparks", "The outlet by the sink sparked when I plugged in a dryer.", "approved", "electrical", "high", 2, 30)
        r5 = req("301", "301", "Dishwasher will not drain", "Water stays at the bottom after every cycle.", "waiting_for_approval", "appliance", "normal", 3, 100)
        w5 = wo(r5, "pending_approval", None, 72000, "Check drain pump and hose")
        db.add(Approval(org_id=org.id, kind="vendor_assignment", work_order_id=w5.id, requested_by_id=coord.id, status="pending",
                        payload={"vendor_id": v_hand.id, "vendor_name": v_hand.name, "estimated_cost_cents": 72000,
                                 "scheduled_for": None, "note": "", "threshold_cents": 50000},
                        reason="Estimated cost $720.00 is at or above the $500.00 approval threshold"))
        r6 = req("B1", "B1", "Water heater leaking", "Water pooling under the water heater in the utility closet.", "scheduled", "plumbing", "high", 4, 20)
        w6 = wo(r6, "scheduled", v_plumb, 28000); w6.scheduled_for = now + timedelta(days=1)
        r7 = req("C1", "C1", "Hallway light flickers", "The light in the hallway flickers on and off.", "in_progress", "electrical", "normal", 6, -24)
        wo(r7, "in_progress", v_elec, 9000)
        r8 = req("C2", "C2", "AC blowing warm air", "Air conditioner runs but the air is not cold.", "completed", "hvac", "high", 8, -10)
        w8 = wo(r8, "completed", v_hvac, 35000, "Inspect refrigerant and filter"); w8.completed_at = now - timedelta(days=1)
        w8.actual_cost_cents, w8.completion_notes = 31500, "Replaced the filter and recharged refrigerant."
        r9 = req("101", "101", "Replace smoke detector battery", "Detector chirps every minute.", "closed", "general", "low", 20)
        w9 = wo(r9, "verified", v_hand, 4000); w9.actual_cost_cents = 3500
        r9.closed_at, r9.verified_at, r9.completed_at = now - timedelta(days=15), now - timedelta(days=16), now - timedelta(days=17)
        r10 = req("201", "201", "Window will not lock", "The bedroom window latch is broken.", "cancelled", "locks_security", "low", 12)
        r10.cancel_reason = "Tenant fixed it themselves."
        req("202", None, "Front door sticks in humid weather", "Reported by staff during a walk-through.", "approved", "general", "low", 5, 200, "staff")
        req("102", "102", "Mice in the pantry", "Droppings seen twice this week.", "approved", "pest_control", "normal", 9, -48)
        db.add(Communication(org_id=org.id, request_id=r6.id, work_order_id=w6.id, tenant_id=tn["B1"].id, recipient_type="tenant",
                             to_email=tn["B1"].email, subject="Plumber visit for your water heater",
                             body="Hello Morgan,\n\nA plumber is scheduled to look at your water heater tomorrow.\n\nThank you,\nProperty management team",
                             status="draft", source="template", created_by_id=coord.id))
        db.add(Notification(org_id=org.id, user_id=mgr.id, kind="approval", title="Approval needed",
                            body="Dependable Handyman for 'Dishwasher will not drain' ($720.00)", link="/approvals"))
        db.add(ActivityLog(org_id=org.id, actor_id=users["owner"].id, action="demo.seeded", entity_type="organization",
                           entity_id=org.id, summary="Fictional demo data loaded"))
        db.commit()
        creds = {"password": password, "emails": EMAILS, "other_org_email": OTHER_ORG_EMAIL}
        return creds
    finally:
        db.close()


def main() -> None:
    creds = seed(reset="--reset" in sys.argv)
    if creds is None:
        print("The database already has data, so nothing was added. Use --reset to wipe the LOCAL demo database first.")
        return
    lines = ["PROPVERA DEMO LOGINS (fictional data, local use only)", "", f"Password for every demo user: {creds['password']}", ""]
    lines += [f"  {role:<24} {email}" for role, email in creds["emails"].items()]
    lines += ["", f"  second organization owner   {creds['other_org_email']}  (proves data isolation)"]
    text = "\n".join(lines)
    (config.DATA_DIR / "demo_credentials.txt").write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"\nSaved to {config.DATA_DIR / 'demo_credentials.txt'}")


if __name__ == "__main__":
    main()
