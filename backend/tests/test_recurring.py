"""P2.3 Recurring maintenance issue detection."""
from datetime import timedelta

from sqlalchemy import update

from app.db import SessionLocal
from app.models import MaintenanceRequest, WorkOrder, utcnow
from conftest import add_member, signup, world
from test_verification import LONG, completed_wo


def setup(client):
    o = signup(client)
    return o, world(o)


def make(o, ids, cat="plumbing", title="Kitchen sink leaking", desc="Water dripping under the sink.", created=1, resolved=None, unit=None, vendor=False):
    """A reviewed request created `created` days ago; optionally resolved `resolved` days ago."""
    u = unit or ids["unit"]
    r = o.ok("post", "/api/requests", {"unit_id": u, "title": title, "description": desc, "source": "phone"})
    o.ok("post", f"/api/requests/{r['id']}/review", {"category": cat, "priority": "normal"})
    if vendor:
        w = o.ok("post", f"/api/requests/{r['id']}/work-orders", {"instructions": "Fix"})
        o.ok("post", f"/api/work-orders/{w['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 100})
    vals = {"created_at": utcnow() - timedelta(days=created)}
    if resolved is not None:
        vals.update(completed_at=utcnow() - timedelta(days=resolved), status="closed")
    with SessionLocal() as db:
        db.execute(update(MaintenanceRequest).where(MaintenanceRequest.id == r["id"]).values(**vals))
        db.commit()
    return r["id"]


def unit(o, ids, n):
    return o.ok("post", "/api/units", {"property_id": ids["property"], "unit_number": n})["id"]


def pats(o, **q):
    return o.get("/api/recurring", params=q).json()


def by_type(o, t, **q):
    return [p for p in pats(o, **q)["patterns"] if p["type"] == t]


def test_nothing_recurring_gives_empty_honest_result(client):
    o, ids = setup(client)
    make(o, ids)
    d = pats(o)
    assert d["patterns"] == [] and d["total"] == 0
    assert any("Asset or equipment records do not exist" in x for x in d["not_available"])


def test_two_then_three_in_same_unit(client):
    o, ids = setup(client)
    a, b = make(o, ids, created=30), make(o, ids, created=5)
    p = by_type(o, "repeat_in_unit")[0]
    assert p["strength"] == "weak" and p["count"] == 2 and {r["id"] for r in p["records"]} == {a, b}
    assert "2 requests for plumbing in unit 3B" in p["why"] and "not a diagnosis" in p["caveat"]
    make(o, ids, created=2)
    assert by_type(o, "repeat_in_unit")[0]["strength"] == "moderate"


def test_different_category_or_cancelled_or_uncategorized_do_not_count(client):
    o, ids = setup(client)
    make(o, ids, cat="plumbing", created=20)
    make(o, ids, cat="electrical", title="Outlet dead", desc="Bedroom outlet has no power.", created=10)
    c = make(o, ids, cat="plumbing", created=5)
    o.ok("post", f"/api/requests/{c}/cancel", {"reason": "Duplicate entry"})
    r = o.ok("post", "/api/requests", {"unit_id": ids["unit"], "title": "Sink drips again", "description": "Water under sink again.", "source": "phone"})
    assert by_type(o, "repeat_in_unit") == []  # a new, uncategorized request is not grouped by category
    assert r["id"]


def test_came_back_after_resolution_is_strong_with_days(client):
    o, ids = setup(client)
    first = make(o, ids, created=40, resolved=20)
    second = make(o, ids, created=10)
    p = by_type(o, "repeat_in_unit")[0]
    assert p["strength"] == "strong" and p["came_back"] == 1
    assert f"#{second} was reported 10 days after #{first} was resolved" in p["why"]
    # too late to count as 'came back' (more than 30 days after resolution) stays weak
    o2, ids2 = setup_second(client)
    make(o2, ids2, created=150, resolved=100)
    make(o2, ids2, created=10)
    assert by_type(o2, "repeat_in_unit")[0]["strength"] == "weak"


def setup_second(client):
    o = signup(client, "Org C", "owner@orgc.example.com", "Cy Owner")
    return o, world(o)


def test_window_days_limits_history(client):
    o, ids = setup(client)
    make(o, ids, created=150)
    make(o, ids, created=140)
    assert pats(o, days=180)["total"] == 1
    assert pats(o, days=100)["total"] == 0


def test_building_pattern_across_units(client):
    o, ids = setup(client)
    u2, u3 = unit(o, ids, "4A"), unit(o, ids, "5C")
    make(o, ids, created=20, title="Ceiling stain bathroom", desc="Brown ceiling stain from upstairs pipe")
    make(o, ids, created=15, unit=u2, title="Ceiling stain kitchen", desc="Ceiling stain growing, pipe above")
    make(o, ids, created=3, unit=u3, title="Ceiling stain hall", desc="Ceiling stain and drip from pipe")
    p = by_type(o, "building_pattern")[0]
    assert p["strength"] == "moderate" and p["units"] == 3 and p["count"] == 3
    assert "ceiling" in p["shared_words"] and "stain" in p["shared_words"]
    assert "coincidence" in p["why"]
    # two units only is not enough
    o2, ids2 = setup_second(client)
    make(o2, ids2, created=5)
    make(o2, ids2, created=4, unit=unit(o2, ids2, "9Z"))
    assert by_type(o2, "building_pattern") == []


def test_category_trend_needs_three_and_growth(client):
    o, ids = setup(client)
    units = [ids["unit"], unit(o, ids, "6A"), unit(o, ids, "6B")]
    for i, u in enumerate(units):
        make(o, ids, cat="hvac", title=f"No cooling {i}", desc="AC not cooling", created=5 + i, unit=u)
    t = by_type(o, "category_trend")[0]
    assert t["current"] == 3 and t["previous"] == 0 and "Counts this small" in t["why"]
    # steady volume is not a trend: 3 now and 3 before
    o2, ids2 = setup_second(client)
    us = [ids2["unit"], unit(o2, ids2, "7A"), unit(o2, ids2, "7B")]
    for i, u in enumerate(us):
        make(o2, ids2, cat="hvac", title=f"No cooling {i}", desc="AC not cooling", created=5 + i, unit=u)
        make(o2, ids2, cat="hvac", title=f"Earlier cooling {i}", desc="AC not cooling", created=40 + i, unit=u)
    assert by_type(o2, "category_trend") == []


def test_reopened_work_is_strong_direct_evidence(client):
    o, ids = setup(client)
    r, w = completed_wo(o, ids)
    o.ok("post", f"/api/work-orders/{w['id']}/verify", {"decision": "approve"})
    o.ok("post", f"/api/work-orders/{w['id']}/reopen", {"reason": "Leak returned after two days"})
    p = by_type(o, "reopened_work")[0]
    assert p["strength"] == "strong" and p["work_order_id"] == w["id"] and "did not hold" in p["why"]
    assert [x["id"] for x in p["records"]] == [r["id"]]


def test_vendor_pattern_is_an_association_not_a_verdict(client):
    o, ids = setup(client)
    for k in range(2):
        u = unit(o, ids, f"8{k}")
        make(o, ids, created=60, resolved=40, unit=u, vendor=True)
        make(o, ids, created=20, unit=u)
    v = by_type(o, "vendor_recurring")[0]
    assert v["vendor_name"] == "Aqua Pros" and v["cases"] == 2 and v["strength"] == "moderate"
    assert "not a finding about the vendor's quality" in v["why"]


def test_equipment_mentions_are_labelled_text_based(client):
    o, ids = setup(client)
    make(o, ids, cat="plumbing", title="No hot water", desc="The water heater is cold", created=30)
    make(o, ids, cat="hvac", title="Strange noise", desc="Water heater banging at night", created=5)
    e = by_type(o, "equipment_mentioned")[0]
    assert e["equipment_term"] == "water heater" and e["strength"] == "weak" and "no equipment records" in e["why"]


def test_review_dismiss_hides_until_it_grows(client):
    o, ids = setup(client)
    make(o, ids, created=30)
    make(o, ids, created=5)
    key = by_type(o, "repeat_in_unit")[0]["key"]
    assert o.post("/api/recurring/review", {"pattern_key": key, "status": "dismissed", "note": ""}).status_code == 422
    assert o.post("/api/recurring/review", {"pattern_key": "unit:999:none", "status": "reviewed"}).status_code == 404
    o.ok("post", "/api/recurring/review", {"pattern_key": key, "status": "dismissed", "note": "Known: tenant misuse, advised"})
    assert pats(o)["total"] == 0
    shown = pats(o, include_reviewed=True)["patterns"][0]
    assert shown["review"]["status"] == "dismissed" and shown["review"]["grew_since"] is False
    make(o, ids, created=1)  # grows to 3
    grown = pats(o)["patterns"][0]
    assert grown["count"] == 3 and grown["review"]["grew_since"] is True and grown["review"]["count_at_review"] == 2
    assert "recurring.reviewed" in [a["action"] for a in o.get("/api/org/activity").json()["items"]]
    staff = add_member(o, "staff")
    assert staff.post("/api/recurring/review", {"pattern_key": key, "status": "reviewed"}).status_code == 403
    assert staff.get("/api/recurring").status_code == 200


def test_filters_and_request_view(client):
    o, ids = setup(client)
    a = make(o, ids, created=40, resolved=20)
    b = make(o, ids, created=10)
    assert pats(o, strength="weak")["total"] == 0 and pats(o, strength="strong")["total"] >= 1
    assert pats(o, type="building_pattern")["total"] == 0
    assert pats(o, property_id=ids["property"] + 50)["total"] == 0
    rp = o.get(f"/api/requests/{b}/recurring").json()["patterns"]
    assert rp and any(r["id"] == a for r in rp[0]["records"])
    assert o.get("/api/requests/999999/recurring").status_code == 404


def test_scope_and_organization_isolation(client):
    o, ids = setup(client)
    p2 = o.ok("post", "/api/properties", {"name": "Elm Court", "address_line1": "2 Elm", "city": "Austin", "region": "tx", "postal_code": "78701"})
    make(o, ids, created=30)
    make(o, ids, created=5)
    key = by_type(o, "repeat_in_unit")[0]["key"]
    pm = add_member(o, "property_manager", property_ids=[p2["id"]])
    assert pats(pm)["total"] == 0
    assert pm.post("/api/recurring/review", {"pattern_key": key, "status": "reviewed"}).status_code == 404
    other = signup(client, "Org B", "owner@orgb.example.com", "Bea")
    assert pats(other)["total"] == 0 and other.post("/api/recurring/review", {"pattern_key": key, "status": "reviewed"}).status_code == 404
    pm_ok = add_member(o, "maintenance_coordinator", property_ids=[ids["property"]])
    assert pats(pm_ok)["total"] == 1
