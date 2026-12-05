"""P2.5 Explainable property health."""
from datetime import timedelta

from sqlalchemy import update

from app.db import SessionLocal
from app.models import MaintenanceRequest, WorkOrder, utcnow
from conftest import add_member, signup, world
from test_analytics import finish
from test_recurring import make, unit
from test_sla import scan, shift
from test_verification import completed_wo


def setup(client):
    o = signup(client)
    return o, world(o)


def H(o, pid):
    r = o.get(f"/api/properties/{pid}/health")
    assert r.status_code == 200, r.text
    return r.json()


def F(h, key):
    return next(f for f in h["factors"] if f["key"] == key)


def test_quiet_property_has_no_concerns_but_says_what_it_cannot_assess(client):
    o, ids = setup(client)
    make(o, ids, created=1)
    h = H(o, ids["property"])
    assert h["attention_level"] == "no_concerns" and h["recommended_actions"] == []
    assert F(h, "inspections")["status"] == "no_data" and "does not store inspection" in F(h, "inspections")["measure"]
    assert F(h, "sla")["status"] == "unknown" and "Not enough data" in F(h, "sla")["measure"]
    assert "Inspection records" in h["not_assessed"] and "not a score" in h["disclaimer"]
    assert "score" not in h and all("score" not in f for f in h["factors"])


def test_every_factor_carries_its_rule_and_numbers(client):
    o, ids = setup(client)
    h = H(o, ids["property"])
    for f in h["factors"]:
        assert f["rule"] and f["measure"] and f["status"] in ("ok", "watch", "action", "unknown", "no_data")


def test_backlog_thresholds(client):
    o, ids = setup(client)
    make(o, ids, created=20)
    b = F(H(o, ids["property"]), "backlog")
    assert b["status"] == "watch" and b["values"]["oldest_days"] == 20 and b["records"][0]["detail"] == "20 days old"
    make(o, ids, created=40)
    h = H(o, ids["property"])
    assert F(h, "backlog")["status"] == "action" and h["attention_level"] == "action_needed"
    assert any(a["factor"] == "Maintenance backlog" for a in h["recommended_actions"])


def test_overdue_distinguishes_watch_and_action(client):
    o, ids = setup(client)
    r = make(o, ids, created=1)
    shift(r, due_date=utcnow() - timedelta(hours=5))
    assert F(H(o, ids["property"]), "overdue")["status"] == "watch"
    shift(r, due_date=utcnow() - timedelta(hours=100))
    f = F(H(o, ids["property"]), "overdue")
    assert f["status"] == "action" and f["values"] == {"overdue": 1, "critical": 1}


def test_sla_factor_needs_five_resolved_and_uses_thresholds(client):
    o, ids = setup(client)
    for i in range(5):
        rid = make(o, ids, created=20 + i)
        finish(rid, 30, due_in_days=1 if i < 3 else 5)  # three late (30h > 24h), two on time
    f = F(H(o, ids["property"]), "sla")
    assert f["status"] == "action" and f["values"]["rate_percent"] == 40.0 and "40.0% completed on time" in f["measure"]


def test_repeated_issues_and_equipment_are_explained(client):
    o, ids = setup(client)
    make(o, ids, created=40, resolved=20)
    make(o, ids, created=10)
    f = F(H(o, ids["property"]), "repeated")
    assert f["status"] == "action" and f["values"]["strong"] == 1 and "after" in f["records"][0]["detail"]
    o2 = signup(client, "Org B", "owner@orgb.example.com", "Bea")
    ids2 = world(o2)
    for i in range(3):
        make(o2, ids2, cat=["plumbing", "hvac", "electrical"][i], title=f"Water heater problem {i}", desc="The water heater again", created=5 + i * 8)
    e = F(H(o2, ids2["property"]), "equipment")
    assert e["status"] == "watch" and "water heater" in e["records"][0]["title"]


def test_vendor_and_verification_factors(client):
    o, ids = setup(client)
    r = make(o, ids, created=10, vendor=True)
    from test_sla import age_events
    age_events(r, 200)
    scan(o)
    v = F(H(o, ids["property"]), "vendors")
    assert v["status"] == "watch" and "Aqua Pros" in v["measure"] and "open delay" in v["measure"]
    r2, w2 = completed_wo(o, ids, title="Leak done")
    with SessionLocal() as db:
        db.execute(update(WorkOrder).where(WorkOrder.id == w2["id"]).values(completed_at=utcnow() - timedelta(hours=100)))
        db.commit()
    ver = F(H(o, ids["property"]), "verification")
    assert ver["status"] == "watch" and ver["values"]["waiting"] == 1


def test_overview_sorts_by_attention_and_respects_scope(client):
    o, ids = setup(client)
    p2 = o.ok("post", "/api/properties", {"name": "Elm Court", "address_line1": "2 Elm", "city": "Austin", "region": "tx", "postal_code": "78701"})
    make(o, ids, created=40)
    ov = o.get("/api/property-health").json()
    assert [p["property_name"] for p in ov["properties"]] == ["Oak Plaza", "Elm Court"]
    assert ov["properties"][0]["attention_level"] == "action_needed" and ov["properties"][0]["concerns"][0]["key"] == "backlog"
    assert ov["properties"][1]["attention_level"] == "no_concerns" and ov["rules"]["inspections"]
    pm = add_member(o, "property_manager", property_ids=[p2["id"]])
    assert [p["property_name"] for p in pm.get("/api/property-health").json()["properties"]] == ["Elm Court"]
    assert pm.get(f"/api/properties/{ids['property']}/health").status_code == 404
    other = signup(client, "Org C", "owner@orgc.example.com", "Cy")
    assert other.get(f"/api/properties/{ids['property']}/health").status_code == 404
    assert other.get("/api/property-health").json()["properties"] == []
    staff = add_member(o, "staff")
    assert staff.get(f"/api/properties/{ids['property']}/health").status_code == 200


def test_requests_of_the_same_age_do_not_break_the_backlog_list(client):
    o, ids = setup(client)
    make(o, ids, created=20)
    make(o, ids, created=20)
    make(o, ids, created=20)
    b = F(H(o, ids["property"]), "backlog")
    assert b["status"] == "watch" and len(b["records"]) == 3 and b["values"]["open"] == 3
