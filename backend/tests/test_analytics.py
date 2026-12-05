"""P2.4 Operational analytics: every number is checked against records created in the test."""
from datetime import timedelta

from sqlalchemy import update

from app.db import SessionLocal
from app.models import MaintenanceRequest, WorkOrder, utcnow
from conftest import add_member, signup, world
from test_recurring import make, unit


def setup(client):
    o = signup(client)
    return o, world(o)


def A(o, **q):
    r = o.get("/api/analytics", params=q)
    assert r.status_code == 200, r.text
    return r.json()


def finish(rid, hours_after_created, due_in_days=None, cost=None, est=None, status="closed"):
    """Mark a request completed `hours_after_created` hours after creation; optionally set due date / WO costs."""
    with SessionLocal() as db:
        r = db.get(MaintenanceRequest, rid)
        done = r.created_at + timedelta(hours=hours_after_created)
        vals = {"completed_at": done, "status": status}
        if due_in_days is not None:
            vals["due_date"] = r.created_at + timedelta(days=due_in_days)
        db.execute(update(MaintenanceRequest).where(MaintenanceRequest.id == rid).values(**vals))
        for w in db.query(WorkOrder).filter(WorkOrder.request_id == rid):
            db.execute(update(WorkOrder).where(WorkOrder.id == w.id).values(completed_at=done, status="completed", actual_cost_cents=cost, estimated_cost_cents=est))
        db.commit()


def test_empty_org_gives_zeros_and_no_invented_rates(client):
    o, ids = setup(client)
    d = A(o)
    assert d["totals"] == {"created": 0, "resolved": 0, "open_now": 0, "overdue_now": 0}
    assert d["resolution"]["overall"] == {"n": 0, "median": None, "mean": None}
    assert d["sla_compliance"]["rate_percent"] is None and d["cost"]["total_actual_cents"] == 0
    assert d["vendors"] == [] and d["properties"] == [] and "Nothing is estimated" in A(o)["method"]


def test_volume_open_and_backlog_age(client):
    o, ids = setup(client)
    make(o, ids, created=1)
    make(o, ids, created=5)
    make(o, ids, created=10)
    make(o, ids, created=30)
    d = A(o, days=90)
    assert d["totals"]["created"] == 4 and d["totals"]["open_now"] == 4
    assert sum(x["created"] for x in d["volume"]) == 4
    assert d["backlog_age"] == {"0-2 days": 1, "3-7 days": 1, "8-14 days": 1, "15+ days": 1}
    narrow = A(o, days=7)
    assert narrow["totals"]["created"] == 2 and narrow["totals"]["open_now"] == 4  # open backlog is a snapshot
    assert A(o, days=400)["range"]["granularity"] == "month" and d["range"]["granularity"] == "week"


def test_resolution_time_and_compliance(client):
    o, ids = setup(client)
    for i, h in enumerate([10, 20, 30, 40, 50]):
        rid = make(o, ids, created=20 + i)
        finish(rid, h, due_in_days=1 if h <= 30 else 3)  # due after 24h or 72h
    # 10,20 on time (due 24h), 30 late for a 24h... recompute: due_in_days=1 for h<=30 -> 10,20 met, 30 missed(30>24); 40,50 due 72h -> met
    d = A(o)
    assert d["resolution"]["overall"] == {"n": 5, "median": 30.0, "mean": 30.0}
    assert d["sla_compliance"]["met"] == 4 and d["sla_compliance"]["missed"] == 1 and d["sla_compliance"]["rate_percent"] == 80.0
    assert d["resolution"]["by_category"]["plumbing"]["n"] == 5
    assert d["totals"]["resolved"] == 5 and d["totals"]["open_now"] == 0


def test_small_samples_are_withheld(client):
    o, ids = setup(client)
    for i, h in enumerate([10, 20]):
        finish(make(o, ids, created=10 + i), h, due_in_days=1)
    d = A(o)
    assert d["resolution"]["overall"]["n"] == 2 and d["resolution"]["overall"]["median"] is None
    assert d["sla_compliance"]["rate_percent"] is None and "Fewer than 5" in d["sla_compliance"]["note"]


def test_categories_with_previous_period(client):
    o, ids = setup(client)
    for c in range(3):
        make(o, ids, cat="plumbing", created=5 + c)
    make(o, ids, cat="electrical", title="Outlet", desc="Dead outlet", created=6)
    make(o, ids, cat="plumbing", created=100)  # previous 90-day period
    d = A(o, days=90)
    cats = {c["category"]: c for c in d["categories"]}
    assert cats["plumbing"]["count"] == 3 and cats["plumbing"]["previous_period"] == 1 and cats["plumbing"]["share_percent"] == 75.0
    assert cats["electrical"]["count"] == 1
    assert A(o, category="electrical")["totals"]["created"] == 1


def test_vendor_workload_and_cost_only_where_recorded(client):
    o, ids = setup(client)
    done = []
    for i in range(3):
        rid = make(o, ids, created=20 - i, vendor=True)
        finish(rid, 24 * (i + 1), due_in_days=2, cost=10000 * (i + 1), est=9000)
        done.append(rid)
    pending = make(o, ids, created=3, vendor=True)  # assigned, still active
    nocost = make(o, ids, created=4, vendor=True)
    finish(nocost, 5, due_in_days=2)  # completed without cost
    d = A(o)
    v = d["vendors"][0]
    assert v["vendor_name"] == "Aqua Pros" and v["active_now"] == 1 and v["completed_in_period"] == 4
    assert v["actual_cost_cents"] == 60000 and v["costed"] == 3
    c = d["cost"]
    assert c["completed_jobs"] == 4 and c["jobs_with_actual_cost"] == 3 and c["total_actual_cents"] == 60000
    assert c["estimate_vs_actual"] == {"n": 3, "estimated_cents": 27000, "actual_cents": 60000}
    assert c["by_category"]["plumbing"]["n"] == 3 and c["by_category"]["plumbing"]["average"] == 200.0
    assert d["data_quality"]["completed_without_cost"] == 1
    assert A(o, vendor_id=ids["vendor"] + 99)["vendors"] == []


def test_verification_status_counts(client):
    from test_verification import completed_wo
    o, ids = setup(client)
    r1, w1 = completed_wo(o, ids, title="Leak A")
    r2, w2 = completed_wo(o, ids, title="Leak B")
    r3, w3 = completed_wo(o, ids, title="Leak C")
    o.ok("post", f"/api/work-orders/{w1['id']}/verify", {"decision": "approve"})
    o.ok("post", f"/api/work-orders/{w2['id']}/verify", {"decision": "request_info", "note": "Need a photo please"})
    v = A(o)["verification"]
    assert v["verified_in_period"] == 1 and v["information_requested"] == 1 and v["awaiting"] == 1 and v["info_requested_in_period"] == 1
    o.ok("post", f"/api/work-orders/{w1['id']}/reopen", {"reason": "Leak is back again"})
    assert A(o)["verification"]["reopened_in_period"] == 1


def test_property_level_and_scope(client):
    o, ids = setup(client)
    p2 = o.ok("post", "/api/properties", {"name": "Elm Court", "address_line1": "2 Elm", "city": "Austin", "region": "tx", "postal_code": "78701"})
    u2 = o.ok("post", "/api/units", {"property_id": p2["id"], "unit_number": "1"})["id"]
    make(o, ids, created=2)
    make(o, ids, created=3)
    make(o, ids, created=4, unit=u2)
    d = A(o)
    names = {p["property_name"]: p for p in d["properties"]}
    assert names["Oak Plaza"]["created"] == 2 and names["Elm Court"]["created"] == 1
    assert sum(t["created"] for t in names["Oak Plaza"]["trend"]) == 2
    assert A(o, property_id=p2["id"])["totals"]["created"] == 1
    pm = add_member(o, "property_manager", property_ids=[p2["id"]])
    s = A(pm)
    assert s["totals"]["created"] == 1 and [p["property_name"] for p in s["properties"]] == ["Elm Court"]
    other = signup(client, "Org B", "owner@orgb.example.com", "Bea")
    assert A(other)["totals"]["created"] == 0


def test_validation_permissions_and_export(client):
    o, ids = setup(client)
    assert o.get("/api/analytics", params={"category": "nonsense"}).status_code == 422
    assert o.get("/api/analytics", params={"priority": "urgent"}).status_code == 422
    assert o.get("/api/analytics", params={"days": 3}).status_code == 422
    assert o.get("/api/analytics", params={"date_from": "2026-12-01T00:00:00Z", "date_to": "2026-11-01T00:00:00Z"}).status_code == 422
    assert o.get("/api/analytics", params={"date_from": "2020-01-01T00:00:00Z", "date_to": "2026-11-01T00:00:00Z"}).status_code == 422
    make(o, ids, created=2)
    csv = o.get("/api/analytics/export?section=volume")
    assert csv.status_code == 200 and csv.headers["content-type"].startswith("text/csv") and csv.text.splitlines()[0] == "period,created,resolved"
    assert "analytics.exported" in [a["action"] for a in o.get("/api/org/activity").json()["items"]]
    staff = add_member(o, "staff")
    assert staff.get("/api/analytics").status_code == 200 and staff.get("/api/analytics/export").status_code == 403
