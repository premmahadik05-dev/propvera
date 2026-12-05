"""P2.2 SLA monitoring and delay intelligence. Delays are created by moving real timestamps in the database."""
from datetime import timedelta

from sqlalchemy import select, update

from app.db import SessionLocal
from app.models import MaintenanceRequest, RequestEvent, SLAAlert, WorkOrder, WorkOrderEvent, utcnow
from conftest import add_member, approved_request, signup, world, new_request
from test_verification import completed_wo


def shift(rid=None, wid=None, **fields):
    """Set timestamps on a request and/or work order directly (simulates the passage of time)."""
    with SessionLocal() as db:
        if rid and fields:
            db.execute(update(MaintenanceRequest).where(MaintenanceRequest.id == rid).values(**{k: v for k, v in fields.items() if k in ("due_date", "created_at", "reviewed_at", "completed_at")}))
        db.commit()


def age_events(rid, hours):
    """Make every recorded event on a request (and its work orders) `hours` old."""
    t = utcnow() - timedelta(hours=hours)
    with SessionLocal() as db:
        db.execute(update(RequestEvent).where(RequestEvent.request_id == rid).values(created_at=t))
        db.execute(update(MaintenanceRequest).where(MaintenanceRequest.id == rid).values(created_at=t))
        wids = [w for w in db.scalars(select(WorkOrder.id).where(WorkOrder.request_id == rid))]
        if wids:
            db.execute(update(WorkOrderEvent).where(WorkOrderEvent.work_order_id.in_(wids)).values(created_at=t))
            db.execute(update(WorkOrder).where(WorkOrder.id.in_(wids)).values(created_at=t))
        db.commit()


def scan(o):
    return o.ok("post", "/api/sla/scan")


def att(o, **q):
    return o.get("/api/sla/attention", params=q).json()


def kinds(o):
    return sorted((i["request_id"], i["kind"]) for i in att(o)["items"])


def test_default_policy_and_validation(client):
    o = signup(client)
    p = o.get("/api/sla/policy").json()
    assert p["policy"]["warn_percent"] == 75 and p["policy"]["assign_hours"]["emergency"] == 1
    assert o.put("/api/sla/policy", {"warn_percent": 5}).status_code == 422
    assert o.put("/api/sla/policy", {"assign_hours": {"urgent": 3}}).status_code == 422
    assert o.put("/api/sla/policy", {"start_hours": {"normal": 0}}).status_code == 422
    r = o.ok("put", "/api/sla/policy", {"warn_percent": 60, "assign_hours": {"normal": 12}})
    assert r["policy"]["warn_percent"] == 60 and r["policy"]["assign_hours"] == {"emergency": 1, "high": 8, "normal": 12, "low": 72}
    assert "sla.policy_updated" in [a["action"] for a in o.get("/api/org/activity").json()["items"]]
    pm = add_member(o, "property_manager")
    assert pm.put("/api/sla/policy", {"warn_percent": 80}).status_code == 403
    assert pm.get("/api/sla/policy").status_code == 200


def test_fresh_work_has_no_alerts(client):
    o = signup(client)
    ids = world(o)
    approved_request(o, ids)
    scan(o)
    assert att(o)["counts"]["total"] == 0


def test_overdue_with_severity_rules_and_evidence(client):
    o = signup(client)
    ids = world(o)
    now = utcnow()
    em = approved_request(o, ids, priority="emergency", title="Gas smell")
    hi = approved_request(o, ids, priority="high", title="No hot water")
    no = approved_request(o, ids, priority="normal", title="Squeaky door")
    shift(em["id"], due_date=now - timedelta(hours=1))
    shift(hi["id"], due_date=now - timedelta(hours=30))
    shift(no["id"], due_date=now - timedelta(hours=5))
    scan(o)
    items = {i["request_id"]: i for i in att(o)["items"] if i["kind"] == "overdue"}
    assert items[em["id"]]["severity"] == "critical" and items[hi["id"]]["severity"] == "critical" and items[no["id"]]["severity"] == "warning"
    ev = items[hi["id"]]["evidence"]
    assert 29 < ev["hours_over"] < 31 and ev["priority"] == "high" and ev["escalate_to"]
    # sorted: critical emergency first, then critical high, then warning
    order = [i["request_id"] for i in att(o)["items"] if i["kind"] == "overdue"]
    assert order == [em["id"], hi["id"], no["id"]]
    assert "Sorted by severity" in att(o)["sort"]
    # an item that is 72h+ late is critical whatever its priority
    shift(no["id"], due_date=now - timedelta(hours=80))
    scan(o)
    assert {i["request_id"]: i for i in att(o)["items"] if i["kind"] == "overdue"}[no["id"]]["severity"] == "critical"


def test_due_soon_uses_policy_window(client):
    o = signup(client)
    ids = world(o)
    now = utcnow()
    r = approved_request(o, ids, priority="normal")
    # window: reviewed 100h ago, due in 10h -> 91% used (> 75%)
    shift(r["id"], reviewed_at=now - timedelta(hours=100), due_date=now + timedelta(hours=10))
    scan(o)
    it = [i for i in att(o)["items"] if i["request_id"] == r["id"] and i["kind"] == "due_soon"][0]
    assert it["severity"] == "notice" and it["evidence"]["window_used_percent"] >= 90 and 9 < it["evidence"]["hours_left"] < 11
    shift(r["id"], due_date=now + timedelta(hours=2))  # under 4h left -> warning
    scan(o)
    assert [i for i in att(o)["items"] if i["kind"] == "due_soon"][0]["severity"] == "warning"
    # plenty of time left -> no alert, and the old alert is resolved
    shift(r["id"], due_date=now + timedelta(hours=500))
    scan(o)
    assert att(o)["counts"]["by_kind"]["due_soon"] == 0
    hist = o.get("/api/sla/alerts?state=resolved&kind=due_soon").json()
    assert hist["total"] == 1 and hist["items"][0]["resolved_at"]
    # (it is still correctly reported as not assigned: approved 100h ago with no work order)
    assert att(o)["counts"]["by_kind"]["unassigned"] == 1


def test_unreviewed_unassigned_stalled(client):
    o = signup(client)
    ids = world(o)
    fresh = new_request(o, ids, title="Old unreviewed")
    shift(fresh["id"], created_at=utcnow() - timedelta(hours=60))
    appr = approved_request(o, ids, priority="high", title="Waiting for a vendor")
    shift(appr["id"], reviewed_at=utcnow() - timedelta(hours=20))
    age_events(appr["id"], 20)
    scan(o)
    k = kinds(o)
    assert (fresh["id"], "unreviewed") in k
    assert (appr["id"], "unassigned") in k
    un = [i for i in att(o)["items"] if i["kind"] == "unassigned"][0]
    assert un["evidence"]["allowed_hours"] == 8 and un["severity"] == "warning"
    assert "Assign" in un["recommendation"] or "assign" in un["recommendation"]
    # stalled: high priority approved, nothing recorded for 60h (> 24h allowed) -> also stalled
    age_events(appr["id"], 60)
    scan(o)
    st = [i for i in att(o)["items"] if i["kind"] == "stalled" and i["request_id"] == appr["id"]][0]
    assert st["evidence"]["hours_idle"] > 59 and st["severity"] == "critical"  # high priority idle over 2x allowed
    # adding a note counts as activity and clears the stalled alert
    o.ok("post", f"/api/requests/{appr['id']}/notes", {"body": "Called three vendors, waiting for call back"})
    scan(o)
    assert (appr["id"], "stalled") not in kinds(o)


def test_vendor_not_started_and_delayed_vendor_view(client):
    o = signup(client)
    ids = world(o)
    r = approved_request(o, ids, priority="normal", title="Leaky tap")
    w = o.ok("post", f"/api/requests/{r['id']}/work-orders", {"instructions": "Fix"})
    o.ok("post", f"/api/work-orders/{w['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 100})
    scan(o)
    assert att(o)["counts"]["total"] == 0
    age_events(r["id"], 100)  # assigned 100h ago, normal allows 72h
    scan(o)
    it = [i for i in att(o)["items"] if i["kind"] == "vendor_not_started"][0]
    assert it["vendor_name"] == "Aqua Pros" and it["evidence"]["hours_since_assignment"] > 99 and "Aqua Pros" in it["recommendation"]
    dv = att(o)["delayed_vendors"]
    assert dv[0]["vendor_name"] == "Aqua Pros" and dv[0]["open_alerts"] >= 1
    assert dv[0]["late_share_percent"] is None and "Fewer than 3" in dv[0]["history_note"]  # no invented rate
    # starting the work clears it
    o.ok("post", f"/api/work-orders/{w['id']}/status", {"status": "in_progress"})
    scan(o)
    assert "vendor_not_started" not in [k for _, k in kinds(o)]


def test_missed_scheduled_visit_counts_even_if_recent(client):
    o = signup(client)
    ids = world(o)
    r = approved_request(o, ids, priority="high")
    w = o.ok("post", f"/api/requests/{r['id']}/work-orders", {"instructions": "Fix"})
    o.ok("post", f"/api/work-orders/{w['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 100,
                                                        "scheduled_for": (utcnow() + timedelta(hours=1)).isoformat()})
    with SessionLocal() as db:
        db.execute(update(WorkOrder).where(WorkOrder.id == w["id"]).values(scheduled_for=utcnow() - timedelta(hours=5)))
        db.commit()
    scan(o)
    it = [i for i in att(o)["items"] if i["kind"] == "vendor_not_started"][0]
    assert it["evidence"]["visit_time_passed"] is True


def test_awaiting_verification(client):
    o = signup(client)
    ids = world(o)
    r, w = completed_wo(o, ids)
    scan(o)
    assert att(o)["counts"]["total"] == 0
    with SessionLocal() as db:
        db.execute(update(WorkOrder).where(WorkOrder.id == w["id"]).values(completed_at=utcnow() - timedelta(hours=60)))
        db.commit()
    scan(o)
    it = [i for i in att(o)["items"] if i["kind"] == "awaiting_verification"][0]
    assert it["severity"] == "notice" and it["evidence"]["hours_waiting"] > 59
    o.ok("post", f"/api/work-orders/{w['id']}/verify", {"decision": "approve"})
    scan(o)
    assert att(o)["counts"]["total"] == 0


def test_acknowledge_history_and_audit(client):
    o = signup(client)
    ids = world(o)
    r = approved_request(o, ids)
    shift(r["id"], due_date=utcnow() - timedelta(hours=3))
    scan(o)
    a = att(o)["items"][0]
    staff = add_member(o, "staff")
    assert staff.post(f"/api/sla/alerts/{a['id']}/acknowledge", {"note": "x"}).status_code == 403
    ack = o.ok("post", f"/api/sla/alerts/{a['id']}/acknowledge", {"note": "Vendor promised tomorrow"})
    assert ack["acknowledged_at"] and ack["ack_note"] == "Vendor promised tomorrow"
    assert o.post(f"/api/sla/alerts/{a['id']}/acknowledge", {"note": ""}).status_code == 409
    assert "sla.acknowledged" in [x["action"] for x in o.get("/api/org/activity").json()["items"]]
    # still open (acknowledging does not hide a real delay); resolves when the request completes
    assert att(o)["counts"]["total"] == 1
    o.ok("post", f"/api/requests/{r['id']}/cancel", {"reason": "Tenant moved out"})
    scan(o)
    h = o.get("/api/sla/alerts").json()
    assert h["total"] == 1 and h["items"][0]["resolved_at"] and h["items"][0]["acknowledged_at"]
    assert o.get("/api/sla/alerts?state=open").json()["total"] == 0
    assert o.post(f"/api/sla/alerts/{a['id']}/acknowledge", {"note": ""}).status_code == 409  # resolved


def test_scan_is_idempotent_and_tracks_peak_severity(client):
    o = signup(client)
    ids = world(o)
    r = approved_request(o, ids, priority="normal")
    shift(r["id"], due_date=utcnow() - timedelta(hours=5))
    scan(o); scan(o); scan(o)
    assert o.get("/api/sla/alerts").json()["total"] == 1
    shift(r["id"], due_date=utcnow() - timedelta(hours=80))
    scan(o)
    a = o.get("/api/sla/alerts").json()["items"][0]
    assert a["severity"] == "critical" and a["peak_severity"] == "critical"
    shift(r["id"], due_date=utcnow() - timedelta(hours=5))
    scan(o)
    a = o.get("/api/sla/alerts").json()["items"][0]
    assert a["severity"] == "warning" and a["peak_severity"] == "critical"  # peak kept in history


def test_critical_alert_notifies_property_scoped_members(client):
    o = signup(client)
    ids = world(o)
    other = o.ok("post", "/api/properties", {"name": "Elm Court", "address_line1": "2 Elm", "city": "Austin", "region": "tx", "postal_code": "78701"})
    co_all = add_member(o, "maintenance_coordinator")
    co_elm = add_member(o, "maintenance_coordinator", email="elm@example.com", property_ids=[other["id"]])
    r = approved_request(o, ids, priority="emergency")
    w = o.ok("post", f"/api/requests/{r['id']}/work-orders", {"instructions": "Fix"})
    o.ok("post", f"/api/work-orders/{w['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 100})
    age_events(r["id"], 10)
    scan(o)
    assert any("Vendor has not started" in n["title"] for n in co_all.get("/api/notifications").json()["items"])
    assert not any("Vendor has not started" in n["title"] for n in co_elm.get("/api/notifications").json()["items"])


def test_compliance_rate_only_with_enough_data(client):
    o = signup(client)
    ids = world(o)
    assert att(o)["compliance"]["rate_percent"] is None and att(o)["compliance"]["measured"] == 0
    for i in range(5):
        r, w = completed_wo(o, ids, title=f"Job {i}")
        shift(r["id"], due_date=utcnow() + timedelta(days=2) if i < 4 else utcnow() - timedelta(days=1))
    c = att(o)["compliance"]
    assert c["measured"] == 5 and c["met"] == 4 and c["missed"] == 1 and c["rate_percent"] == 80.0


def test_alerts_respect_property_and_organization_scope(client):
    o = signup(client)
    ids = world(o)
    p2 = o.ok("post", "/api/properties", {"name": "Elm Court", "address_line1": "2 Elm", "city": "Austin", "region": "tx", "postal_code": "78701"})
    r = approved_request(o, ids)
    shift(r["id"], due_date=utcnow() - timedelta(hours=3))
    scan(o)
    aid = att(o)["items"][0]["id"]
    pm = add_member(o, "property_manager", property_ids=[p2["id"]])
    assert att(pm)["counts"]["total"] == 0 and pm.get("/api/sla/alerts").json()["total"] == 0
    assert pm.post(f"/api/sla/alerts/{aid}/acknowledge", {"note": ""}).status_code == 404
    other = signup(client, "Org B", "owner@orgb.example.com", "Bea")
    assert att(other)["counts"]["total"] == 0 and other.post(f"/api/sla/alerts/{aid}/acknowledge", {"note": ""}).status_code == 404
    assert att(o, property_id=ids["property"])["counts"]["total"] == 1
    assert att(o, property_id=p2["id"])["counts"]["total"] == 0
    assert [i["kind"] for i in att(o, kind="overdue")["items"]] == ["overdue"]
