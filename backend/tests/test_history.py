"""P3: maintenance memory, cost reference, potential risks."""
from datetime import timedelta

from sqlalchemy import update

from app.db import SessionLocal
from app.models import MaintenanceRequest, WorkOrder, utcnow
from conftest import add_member, signup, world
from test_recurring import make, setup, unit


def resolve(o, ids, rid, cost=None, notes="Replaced the supply valve under the sink.", done="Replaced valve", ago=20, vendor=True):
    w = o.ok("post", f"/api/requests/{rid}/work-orders", {"instructions": "Fix"})
    if vendor:
        o.ok("post", f"/api/work-orders/{w['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 100})
    with SessionLocal() as db:
        db.execute(update(WorkOrder).where(WorkOrder.id == w["id"]).values(status="completed", actual_cost_cents=cost, completion_notes=notes,
                                                                          work_description=done, completed_at=utcnow() - timedelta(days=ago)))
        db.execute(update(MaintenanceRequest).where(MaintenanceRequest.id == rid).values(status="closed", resolution_notes="Valve replaced, tested."))
        db.commit()
    return w["id"]


def test_memory_finds_similar_resolved_case_with_notes_and_vendor(client):
    o, ids = setup(client)
    old = make(o, ids, created=60)
    resolve(o, ids, old, cost=18000)
    new = make(o, ids, created=0)
    m = o.get(f"/api/requests/{new}/memory").json()
    assert [s["id"] for s in m["similar"]] == [old]
    s = m["similar"][0]
    assert s["resolution_notes"] == "Valve replaced, tested." and s["work_orders"][0]["completion_notes"].startswith("Replaced the supply valve")
    assert s["work_orders"][0]["vendor"] == "Aqua Pros" and s["why_similar"]
    assert m["vendors_in_similar_cases"][0]["name"] == "Aqua Pros"
    assert "not AI" in m["method"]


def test_memory_empty_is_honest_and_ignores_unrelated_and_open(client):
    o, ids = setup(client)
    new = make(o, ids, created=0)
    m = o.get(f"/api/requests/{new}/memory").json()
    assert m["similar"] == [] and "No resolved request" in m["note"]
    make(o, ids, title="Hallway light flickering", desc="Bulb buzzes", cat="electrical", created=30, resolved=20)
    make(o, ids, created=10)  # open, similar: must not appear
    assert o.get(f"/api/requests/{new}/memory").json()["similar"] == []


def test_cost_reference_needs_three_recorded_costs_and_never_estimates(client):
    o, ids = setup(client)
    target = make(o, ids, created=0)
    c = o.get(f"/api/requests/{target}/cost-reference").json()
    assert c["available"] and c["all_properties"]["shown"] is False and c["all_properties"]["count"] == 0
    for cost in (10000, 20000):
        resolve(o, ids, make(o, ids, created=40), cost=cost)
    resolve(o, ids, make(o, ids, created=40), cost=None)  # no cost: never counted
    c = o.get(f"/api/requests/{target}/cost-reference").json()
    assert c["all_properties"]["count"] == 2 and c["all_properties"]["shown"] is False and "median_cents" not in c["all_properties"]
    resolve(o, ids, make(o, ids, created=40), cost=60000)
    c = o.get(f"/api/requests/{target}/cost-reference").json()
    a = c["all_properties"]
    assert (a["count"], a["min_cents"], a["median_cents"], a["max_cents"]) == (3, 10000, 20000, 60000)
    assert "not a quote" in c["method"] and len(c["records"]) == 3


def test_cost_reference_requires_category(client):
    o, ids = setup(client)
    r = o.ok("post", "/api/requests", {"unit_id": ids["unit"], "title": "Something broken", "description": "Not sure what", "source": "phone"})
    c = o.get(f"/api/requests/{r['id']}/cost-reference").json()
    assert c["available"] is False and "category" in c["reason"]


def test_risks_rules_and_labels(client):
    o, ids = setup(client)
    assert o.get("/api/risks").json()["risks"] == []
    r = o.ok("post", "/api/requests", {"unit_id": ids["unit"], "title": "Smell of gas in kitchen", "description": "Strong smell of gas near the stove", "source": "phone"})
    with SessionLocal() as db:
        db.execute(update(MaintenanceRequest).where(MaintenanceRequest.id == r["id"]).values(created_at=utcnow() - timedelta(hours=10)))
        db.commit()
    out = o.get("/api/risks").json()
    assert out["label"] == "Potential risks" and "prediction" in out["method"]
    safety = [x for x in out["risks"] if x["rule"] == "safety_wording_unactioned"]
    assert safety and safety[0]["records"][0]["id"] == r["id"] and safety[0]["level"] == "high"
    make(o, ids, title="Ceiling leak", desc="Water leaking from ceiling", created=20)
    make(o, ids, title="Bathroom leak", desc="Leak under basin", created=5)
    assert any(x["rule"] == "water_wording_repeated_in_unit" for x in o.get("/api/risks").json()["risks"])
    for n in ("1A", "1B", "1C"):
        make(o, ids, title="Pipe leak", desc="Leak and damp wall", created=3, unit=unit(o, ids, n))
    assert any(x["rule"] == "water_wording_across_units" for x in o.get("/api/risks").json()["risks"])


def test_history_features_respect_property_scope_and_org(client):
    o, ids = setup(client)
    p2 = o.ok("post", "/api/properties", {"name": "Elm Court", "address_line1": "2 Elm", "city": "Austin", "region": "tx", "postal_code": "78701"})
    old = make(o, ids, created=60)
    resolve(o, ids, old, cost=5000)
    new = make(o, ids, created=0)
    pm = add_member(o, "property_manager", property_ids=[p2["id"]])
    for u in (f"/api/requests/{new}/memory", f"/api/requests/{new}/cost-reference"):
        assert pm.get(u).status_code == 404
    assert pm.get("/api/risks").json()["risks"] == []
    assert pm.get(f"/api/risks?property_id={ids['property']}").status_code == 404
    other = signup(client, "Org B", "owner@orgb.example.com", "Bea")
    assert other.get(f"/api/requests/{new}/memory").status_code == 404
    assert other.get(f"/api/risks?property_id={ids['property']}").status_code == 404
    # a restricted member never sees records of other properties inside "similar" results
    og = add_member(o, "property_manager", email="pm2@x.example.com", property_ids=[ids["property"]])
    assert [s["id"] for s in og.get(f"/api/requests/{new}/memory").json()["similar"]] == [old]
    p2_unit = o.ok("post", "/api/units", {"property_id": p2["id"], "unit_number": "9"})["id"]
    hidden = make(o, ids, created=70, unit=p2_unit)
    resolve(o, ids, hidden, cost=999)
    assert hidden not in [s["id"] for s in og.get(f"/api/requests/{new}/memory").json()["similar"]]


def test_control_center_availability_is_honest_without_a_key(client):
    o, ids = setup(client)
    cc = o.get("/api/ai/control-center").json()
    rows = {f["key"]: f for f in cc["features"]}
    assert rows["maintenance_memory"]["availability"] == "Operational" and rows["knowledge"]["availability"] == "Operational"
    assert rows["ai_classification"]["availability"] != "Operational" and rows["ai_classification"]["live"] != "tested_ok"
    assert {n["key"] for n in cc["not_built"]} >= {"ocr", "resident_ai", "predictive", "vendor_ratings"}
    assert rows["voice_intake"]["availability"] == "Not configured" and rows["semantic_search"]["availability"] == "Not configured"
    assert rows["photo_intake"]["availability"] != "Operational" and rows["resident_portal"]["availability"] == "Operational" and rows["pdf_knowledge"]["availability"] == "Operational"
