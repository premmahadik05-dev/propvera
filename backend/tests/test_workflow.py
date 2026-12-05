from datetime import datetime, timedelta, timezone

from conftest import add_member, approved_request, new_request, open_wo, signup, world


def timeline_kinds(o, rid):
    return [e["kind"] for e in o.get(f"/api/requests/{rid}").json()["timeline"]]


def test_full_lifecycle_from_request_to_closed(client):
    o = signup(client)
    ids = world(o)
    req = new_request(o, ids)
    assert req["status"] == "new" and req["priority"] is None and req["category"] is None
    r = o.ok("post", f"/api/requests/{req['id']}/classify")
    assert r["status"] == "under_review" and r["ai_status"] == "succeeded" and r["ai_provider"] == "stub"
    assert r["priority"] is None  # AI output is only a suggestion until a person approves
    r = o.ok("post", f"/api/requests/{req['id']}/review", {"category": r["ai_result"]["category"], "priority": "normal", "note": "ok"})
    assert r["status"] == "approved" and r["due_date"] is not None and r["reviewed_at"]
    wo = o.ok("post", f"/api/requests/{req['id']}/work-orders", {"instructions": "Fix it"})
    assert wo["status"] == "open"
    wo = o.ok("post", f"/api/work-orders/{wo['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 20000})
    assert wo["status"] == "assigned" and wo["vendor_name"] == "Aqua Pros"
    assert o.get(f"/api/requests/{req['id']}").json()["status"] == "assigned"
    when = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    wo = o.ok("post", f"/api/work-orders/{wo['id']}/status", {"status": "scheduled", "scheduled_for": when})
    assert o.get(f"/api/requests/{req['id']}").json()["status"] == "scheduled"
    o.ok("post", f"/api/work-orders/{wo['id']}/status", {"status": "in_progress"})
    o.ok("post", f"/api/work-orders/{wo['id']}/status", {"status": "waiting_for_parts", "note": "Part ordered"})
    o.ok("post", f"/api/work-orders/{wo['id']}/status", {"status": "in_progress"})
    wo = o.ok("post", f"/api/work-orders/{wo['id']}/status",
              {"status": "completed", "completion_notes": "Replaced trap", "actual_cost_cents": 18000})
    assert wo["status"] == "completed" and o.get(f"/api/requests/{req['id']}").json()["status"] == "completed"
    assert o.post(f"/api/requests/{req['id']}/close", {}).status_code == 409  # must verify first
    wo = o.ok("post", f"/api/work-orders/{wo['id']}/verify", {"decision": "approve", "note": "Checked on site"})
    assert wo["status"] == "verified" and wo["verified_by_name"]
    closed = o.ok("post", f"/api/requests/{req['id']}/close", {"resolution_notes": "Leak fixed"})
    assert closed["status"] == "closed" and closed["closed_at"] and closed["resolution_notes"] == "Leak fixed"
    kinds = timeline_kinds(o, req["id"])
    assert "created" in kinds and "ai" in kinds and "review" in kinds and kinds.count("status") >= 8
    acts = [a["action"] for a in o.get("/api/org/activity?page_size=100").json()["items"]]
    for a in ("request.created", "request.approved", "workorder.assigned", "workorder.verified", "request.closed"):
        assert a in acts


def test_verification_rejection_sends_work_back(client):
    o = signup(client)
    ids = world(o)
    r, wo = open_wo(o, ids)
    o.ok("post", f"/api/work-orders/{wo['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 1000})
    o.ok("post", f"/api/work-orders/{wo['id']}/status", {"status": "in_progress"})
    o.ok("post", f"/api/work-orders/{wo['id']}/status", {"status": "completed", "completion_notes": "done"})
    assert o.post(f"/api/work-orders/{wo['id']}/verify", {"decision": "reject"}).status_code == 422  # needs a reason
    w = o.ok("post", f"/api/work-orders/{wo['id']}/verify", {"decision": "reject", "note": "Still dripping"})
    assert w["status"] == "in_progress"
    assert o.get(f"/api/requests/{r['id']}").json()["status"] == "in_progress"


def test_spend_at_threshold_needs_approval_and_separation_of_duties(client):
    o = signup(client)
    ids = world(o)
    coord = add_member(o, "maintenance_coordinator")
    mgr = add_member(o, "property_manager")
    r = approved_request(coord, ids)
    wo = coord.ok("post", f"/api/requests/{r['id']}/work-orders", {})
    pend = coord.ok("post", f"/api/work-orders/{wo['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 50000})
    assert pend["status"] == "pending_approval" and pend["vendor_id"] is None and pend["pending_approval_id"]
    assert coord.get(f"/api/requests/{r['id']}").json()["status"] == "waiting_for_approval"
    aid = pend["pending_approval_id"]
    assert coord.post(f"/api/approvals/{aid}/decide", {"decision": "approve"}).status_code == 403  # coordinator lacks spend.approve
    assert coord.post(f"/api/work-orders/{wo['id']}/status", {"status": "in_progress"}).status_code == 409
    done = mgr.ok("post", f"/api/approvals/{aid}/decide", {"decision": "approve", "note": "Fine"})
    assert done["status"] == "approved" and done["decided_by_name"]
    w = o.get(f"/api/work-orders/{wo['id']}").json()
    assert w["status"] == "assigned" and w["vendor_name"] == "Aqua Pros"
    assert mgr.post(f"/api/approvals/{aid}/decide", {"decision": "approve"}).status_code == 409  # already decided
    notes = coord.get("/api/notifications").json()
    assert any(n["kind"] == "approval" for n in notes["items"])


def test_cannot_approve_own_spend_request(client):
    o = signup(client)
    ids = world(o)
    mgr = add_member(o, "property_manager")
    r = approved_request(mgr, ids)
    wo = mgr.ok("post", f"/api/requests/{r['id']}/work-orders", {})
    pend = mgr.ok("post", f"/api/work-orders/{wo['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 99999})
    resp = mgr.post(f"/api/approvals/{pend['pending_approval_id']}/decide", {"decision": "approve"})
    assert resp.status_code == 403 and "yourself" in resp.json()["detail"]
    assert o.ok("post", f"/api/approvals/{pend['pending_approval_id']}/decide", {"decision": "approve"})["status"] == "approved"


def test_rejected_approval_returns_work_order_to_open_and_needs_reason(client):
    o = signup(client)
    ids = world(o)
    coord = add_member(o, "maintenance_coordinator")
    r = approved_request(coord, ids)
    wo = coord.ok("post", f"/api/requests/{r['id']}/work-orders", {})
    pend = coord.ok("post", f"/api/work-orders/{wo['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 80000})
    aid = pend["pending_approval_id"]
    assert o.post(f"/api/approvals/{aid}/decide", {"decision": "reject"}).status_code == 422
    assert o.ok("post", f"/api/approvals/{aid}/decide", {"decision": "reject", "note": "Too expensive"})["status"] == "rejected"
    w = o.get(f"/api/work-orders/{wo['id']}").json()
    assert w["status"] == "open" and w["vendor_id"] is None
    assert o.get(f"/api/requests/{r['id']}").json()["status"] == "approved"
    cheap = coord.ok("post", f"/api/work-orders/{wo['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 10000})
    assert cheap["status"] == "assigned"


def test_threshold_is_configurable_by_owner_only(client):
    o = signup(client)
    ids = world(o)
    mgr = add_member(o, "property_manager")
    assert mgr.put("/api/org/settings", {"approval_threshold_cents": 1}).status_code == 403
    o.ok("put", "/api/org/settings", {"approval_threshold_cents": 5000})
    r, wo = open_wo(o, ids)
    assert o.ok("post", f"/api/work-orders/{wo['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 5000})["status"] == "pending_approval"


def test_ai_never_changes_priority_or_status_by_itself(client):
    o = signup(client)
    ids = world(o)
    req = new_request(o, ids, "Smell of gas", "I smell gas near the stove")
    r = o.ok("post", f"/api/requests/{req['id']}/classify")
    assert r["ai_result"]["suggested_priority"] == "emergency" and r["priority"] is None and r["category"] is None
    assert r["status"] == "under_review"


def test_downgrading_ai_emergency_needs_written_reason(client):
    o = signup(client)
    ids = world(o)
    req = new_request(o, ids, "Smell of gas", "I smell gas near the stove")
    o.ok("post", f"/api/requests/{req['id']}/classify")
    bad = o.post(f"/api/requests/{req['id']}/review", {"category": "plumbing", "priority": "normal"})
    assert bad.status_code == 422 and "note" in bad.json()["detail"]
    ok = o.ok("post", f"/api/requests/{req['id']}/review",
              {"category": "plumbing", "priority": "normal", "note": "Tenant confirmed it was a candle"})
    assert ok["priority"] == "normal" and ok["ai_overridden"] is True


def test_review_without_ai_requires_category_and_priority(client):
    o = signup(client)
    ids = world(o)
    req = new_request(o, ids)
    assert o.post(f"/api/requests/{req['id']}/review", {}).status_code == 422
    r = o.ok("post", f"/api/requests/{req['id']}/review", {"category": "plumbing", "priority": "high"})
    assert r["ai_overridden"] is None and r["status"] == "approved"
    assert o.post(f"/api/requests/{req['id']}/review", {"category": "plumbing", "priority": "high"}).status_code == 409


def test_due_date_follows_org_settings_and_priority_raise_tightens(client):
    o = signup(client)
    ids = world(o)
    o.ok("put", "/api/org/settings", {"due_hours": {"high": 10}})
    r = approved_request(o, ids, priority="high")
    due = datetime.fromisoformat(r["due_date"])
    hrs = (due - datetime.now(timezone.utc).replace(tzinfo=due.tzinfo)).total_seconds() / 3600
    assert 9 < hrs < 11
    r2 = approved_request(o, ids, priority="low", title="Other")
    changed = o.ok("post", f"/api/requests/{r2['id']}/priority", {"priority": "emergency"})
    assert changed["priority"] == "emergency"
    assert datetime.fromisoformat(changed["due_date"]) < datetime.fromisoformat(r2["due_date"])
    lowered = o.post(f"/api/requests/{r2['id']}/priority", {"priority": "low"})
    assert lowered.status_code == 422  # lowering an emergency needs a reason
    assert o.post(f"/api/requests/{r2['id']}/priority", {"priority": "low", "note": "Resolved by tenant"}).status_code == 200


def test_edit_rules_and_notes(client):
    o = signup(client)
    ids = world(o)
    req = new_request(o, ids)
    o.ok("put", f"/api/requests/{req['id']}", {"title": "Better title"})
    o.ok("post", f"/api/requests/{req['id']}/review", {"category": "plumbing", "priority": "normal"})
    assert o.put(f"/api/requests/{req['id']}", {"title": "Too late"}).status_code == 409
    n = o.ok("post", f"/api/requests/{req['id']}/notes", {"body": "Called the tenant"})
    assert any(e["kind"] == "note" and e["body"] == "Called the tenant" for e in n["timeline"])
    assert o.post(f"/api/requests/{req['id']}/notes", {"body": "  "}).status_code == 422


def test_editing_text_clears_stale_ai_suggestion(client):
    o = signup(client)
    ids = world(o)
    req = new_request(o, ids)
    o.ok("post", f"/api/requests/{req['id']}/classify")
    r = o.ok("put", f"/api/requests/{req['id']}", {"description": "Actually the ceiling is leaking now"})
    assert r["ai_status"] == "not_run" and r["ai_result"] is None


def test_cancel_rules(client):
    o = signup(client)
    ids = world(o)
    r, wo = open_wo(o, ids)
    assert o.post(f"/api/requests/{r['id']}/cancel", {"reason": "dup"}).status_code == 409  # active work order
    assert o.post(f"/api/work-orders/{wo['id']}/status", {"status": "cancelled"}).status_code == 422  # reason needed
    o.ok("post", f"/api/work-orders/{wo['id']}/status", {"status": "cancelled", "note": "Wrong unit"})
    assert o.get(f"/api/requests/{r['id']}").json()["status"] == "approved"  # request stays open
    wo2 = o.ok("post", f"/api/requests/{r['id']}/work-orders", {})  # a fresh work order can be raised
    assert wo2["id"] != wo["id"]
    o.ok("post", f"/api/work-orders/{wo2['id']}/status", {"status": "cancelled", "note": "again"})
    c = o.ok("post", f"/api/requests/{r['id']}/cancel", {"reason": "Duplicate of another request"})
    assert c["status"] == "cancelled" and c["cancel_reason"]
    assert o.post(f"/api/requests/{r['id']}/cancel", {"reason": "twice"}).status_code == 409


def test_invalid_transitions_and_inactive_vendor(client):
    o = signup(client)
    ids = world(o)
    r, wo = open_wo(o, ids)
    assert o.post(f"/api/work-orders/{wo['id']}/status", {"status": "in_progress"}).status_code == 409  # not assigned yet
    assert o.post(f"/api/requests/{r['id']}/work-orders", {}).status_code == 409  # one active work order at a time
    o.ok("put", f"/api/vendors/{ids['vendor']}", {"name": "Aqua Pros", "trades": ["plumber"], "is_active": False})
    assert o.post(f"/api/work-orders/{wo['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 100}).status_code == 409
    assert o.post(f"/api/work-orders/{wo['id']}/verify", {"decision": "approve"}).status_code == 409


def test_work_order_needs_approved_request(client):
    o = signup(client)
    ids = world(o)
    req = new_request(o, ids)
    assert o.post(f"/api/requests/{req['id']}/work-orders", {}).status_code == 409


def test_overdue_flag_filter_and_notifications(client):
    from app.db import SessionLocal
    from app.models import MaintenanceRequest
    o = signup(client)
    ids = world(o)
    r = approved_request(o, ids, priority="high")
    with SessionLocal() as db:
        row = db.get(MaintenanceRequest, r["id"])
        row.due_date = datetime.now(timezone.utc) - timedelta(days=2)
        db.commit()
    got = o.get(f"/api/requests/{r['id']}").json()
    assert got["is_overdue"] is True
    assert o.get("/api/requests?overdue=true").json()["total"] == 1
    assert o.get("/api/dashboard").json()["totals"]["overdue"] == 1
    n1 = o.get("/api/notifications").json()
    assert any(n["kind"] == "overdue" for n in n1["items"])
    n2 = o.get("/api/notifications").json()
    assert len([n for n in n2["items"] if n["kind"] == "overdue"]) == 1  # de-duplicated, not repeated per poll


def test_notifications_read_and_prefs(client):
    o = signup(client)
    ids = world(o)
    coord = add_member(o, "maintenance_coordinator")
    approved_request(o, ids, priority="emergency")  # emergency alerts the coordinator
    items = coord.get("/api/notifications").json()
    assert items["unread"] >= 1
    nid = items["items"][0]["id"]
    assert coord.ok("post", f"/api/notifications/{nid}/read")["read"] is True
    coord.ok("post", "/api/notifications/read-all")
    assert coord.get("/api/notifications").json()["unread"] == 0
    assert o.post(f"/api/notifications/{nid}/read").status_code == 404  # not the owner's notification
