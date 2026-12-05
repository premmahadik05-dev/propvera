"""P2.1 Evidence-based completion and human verification."""
from conftest import add_member, signup, world, approved_request
from test_roles_isolation import PNG

LONG = "Replaced the leaking P-trap and the supply line, tested for ten minutes, no leak remains under the kitchen sink."


def completed_wo(o, ids, notes=LONG, title="Kitchen sink leaking", cost=None):
    r = approved_request(o, ids, title=title)
    w = o.ok("post", f"/api/requests/{r['id']}/work-orders", {"instructions": "Fix"})
    o.ok("post", f"/api/work-orders/{w['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 10000})
    o.ok("post", f"/api/work-orders/{w['id']}/status", {"status": "in_progress"})
    body = {"status": "completed", "completion_notes": notes}
    if cost is not None:
        body["actual_cost_cents"] = cost
    o.ok("post", f"/api/work-orders/{w['id']}/status", body)
    return r, w


def photo(o, wid, kind="completion_evidence"):
    r = o.c.post("/api/attachments", data={"entity_type": "work_order", "entity_id": wid, "kind": kind},
                 files={"file": ("done.png", PNG, "image/png")}, headers=o.h)
    assert r.status_code == 201, r.text
    return r.json()


def policy(o, **kw):
    return o.ok("put", "/api/org/settings", {"verification_policy": kw})


def report(o, wid, **over):
    body = {"performed_by": "Sam from Aqua Pros", "work_performed": "Replaced trap and supply line.", "issue_resolved": "yes"}
    body.update(over)
    return o.post(f"/api/work-orders/{wid}/completion-report", body)


def setup(client):
    o = signup(client)
    return o, world(o)


def test_completed_is_not_verified_and_appears_in_queue(client):
    o, ids = setup(client)
    r, w = completed_wo(o, ids)
    wo = o.get(f"/api/work-orders/{w['id']}").json()
    assert wo["status"] == "completed" and wo["verified_at"] is None
    q = o.get("/api/verification/queue").json()
    assert q["counts"] == {"awaiting": 1, "info_requested": 0}
    it = q["items"][0]
    assert it["id"] == w["id"] and it["checks_total"] == 5 and it["waiting_hours"] is not None
    assert o.get(f"/api/requests/{r['id']}").json()["status"] == "completed"


def test_verification_detail_checks_and_comparison(client):
    o, ids = setup(client)
    r, w = completed_wo(o, ids, notes="Fixed the pipe and tested the faucet carefully afterwards.")
    d = o.get(f"/api/work-orders/{w['id']}/verification").json()
    met = {c["key"]: c["met"] for c in d["checks"]["items"]}
    assert met["notes"] is True and met["independent"] is False  # same person completed and is viewing
    assert met["report"] is False and met["photo"] is False and met["cost"] is False
    assert d["checks"]["required_failed"] == []  # policy defaults are off
    cmp_ = d["comparison"]
    assert cmp_["complaint"]["title"] == "Kitchen sink leaking"
    assert "leaking" in cmp_["terms_not_mentioned_in_completion"]  # honest word-overlap prompt
    assert "faucet" not in cmp_["terms_not_mentioned_in_completion"]
    assert any("No AI" in x for x in d["limits"])


def test_approve_records_snapshot_timestamp_and_audit(client):
    o, ids = setup(client)
    r, w = completed_wo(o, ids)
    v = o.ok("post", f"/api/work-orders/{w['id']}/verify", {"decision": "approve", "note": "Looks right on site"})
    assert v["status"] == "verified" and v["verified_at"] and v["verified_by_name"]
    d = o.get(f"/api/work-orders/{w['id']}/verification").json()
    assert d["snapshot"]["by"] and set(d["snapshot"]["checks"]) == {"notes", "report", "photo", "cost", "independent"}
    assert any(e["kind"] == "verified" for e in d["history"])
    assert "workorder.verified" in [a["action"] for a in o.get("/api/org/activity").json()["items"]]
    assert o.get(f"/api/requests/{r['id']}").json()["status"] == "verified"


def test_policy_blocks_approval_until_evidence_or_override(client):
    o, ids = setup(client)
    policy(o, require_photo=True, require_cost=True)
    r, w = completed_wo(o, ids)
    res = o.post(f"/api/work-orders/{w['id']}/verify", {"decision": "approve", "note": "ok"})
    assert res.status_code == 409 and res.json()["code"] == "evidence_required"
    assert set(res.json()["required_failed"]) == {"photo", "cost"}
    assert o.get(f"/api/work-orders/{w['id']}").json()["status"] == "completed"
    # a photo of the wrong kind does not count
    photo(o, w["id"], kind="photo")
    assert o.post(f"/api/work-orders/{w['id']}/verify", {"decision": "approve"}).status_code == 409
    photo(o, w["id"])
    res = o.post(f"/api/work-orders/{w['id']}/verify", {"decision": "approve"})
    assert res.status_code == 409 and res.json()["required_failed"] == ["cost"]
    # override needs a real reason and is audited
    assert o.post(f"/api/work-orders/{w['id']}/verify", {"decision": "approve", "override_reason": "short"}).status_code == 409
    v = o.ok("post", f"/api/work-orders/{w['id']}/verify", {"decision": "approve", "override_reason": "Vendor invoice arrives next week"})
    assert v["status"] == "verified"
    acts = o.get("/api/org/activity").json()["items"]
    assert any(a["action"] == "workorder.verified" and "override" in a["summary"] for a in acts)
    snap = o.get(f"/api/work-orders/{w['id']}/verification").json()["snapshot"]
    assert snap["override_reason"] == "Vendor invoice arrives next week" and snap["required_failed"] == ["cost"]


def test_policy_validation_and_permissions(client):
    o, ids = setup(client)
    assert o.put("/api/org/settings", {"verification_policy": {"bogus": True}}).status_code == 422
    assert policy(o, require_photo=True)["verification_policy"]["require_photo"] is True
    pm = add_member(o, "property_manager")
    assert pm.put("/api/org/settings", {"verification_policy": {"require_photo": False}}).status_code == 403


def test_independent_verifier_policy(client):
    o, ids = setup(client)
    policy(o, require_independent_verifier=True)
    coordinator = add_member(o, "maintenance_coordinator")
    r = approved_request(o, ids)
    w = o.ok("post", f"/api/requests/{r['id']}/work-orders", {"instructions": "Fix"})
    o.ok("post", f"/api/work-orders/{w['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 100})
    coordinator.ok("post", f"/api/work-orders/{w['id']}/status", {"status": "in_progress"})
    coordinator.ok("post", f"/api/work-orders/{w['id']}/status", {"status": "completed", "completion_notes": LONG})
    # the coordinator cannot verify anyway (role), the owner is independent of them
    assert coordinator.post(f"/api/work-orders/{w['id']}/verify", {"decision": "approve"}).status_code == 403
    assert o.ok("post", f"/api/work-orders/{w['id']}/verify", {"decision": "approve"})["status"] == "verified"
    # but the owner verifying their own completion is blocked
    r2, w2 = completed_wo(o, ids, title="Second leak")
    res = o.post(f"/api/work-orders/{w2['id']}/verify", {"decision": "approve"})
    assert res.status_code == 409 and res.json()["required_failed"] == ["independent"]


def test_request_info_flow(client):
    o, ids = setup(client)
    pm = add_member(o, "property_manager")
    co = add_member(o, "maintenance_coordinator")
    r = approved_request(o, ids)
    w = o.ok("post", f"/api/requests/{r['id']}/work-orders", {"instructions": "Fix"})
    o.ok("post", f"/api/work-orders/{w['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 100})
    co.ok("post", f"/api/work-orders/{w['id']}/status", {"status": "in_progress"})
    co.ok("post", f"/api/work-orders/{w['id']}/status", {"status": "completed", "completion_notes": LONG})
    assert pm.post(f"/api/work-orders/{w['id']}/verify", {"decision": "request_info", "note": "x"}).status_code == 422
    pm.ok("post", f"/api/work-orders/{w['id']}/verify", {"decision": "request_info", "note": "Please attach a photo of the repaired pipe"})
    q = pm.get("/api/verification/queue?view=info_requested").json()
    assert q["counts"] == {"awaiting": 0, "info_requested": 1} and q["items"][0]["info_request_note"]
    # approve is blocked while information is outstanding
    assert pm.post(f"/api/work-orders/{w['id']}/verify", {"decision": "approve"}).status_code == 409
    # the person who recorded completion was notified
    assert any("More information" in n["title"] for n in co.get("/api/notifications").json()["items"])
    assert co.post(f"/api/work-orders/{w['id']}/provide-info", {"note": "ok"}).status_code == 422
    co.ok("post", f"/api/work-orders/{w['id']}/provide-info", {"note": "Photo attached, see completion evidence"})
    assert pm.get("/api/verification/queue").json()["counts"] == {"awaiting": 1, "info_requested": 0}
    assert pm.ok("post", f"/api/work-orders/{w['id']}/verify", {"decision": "approve"})["status"] == "verified"
    kinds = [e["kind"] for e in pm.get(f"/api/work-orders/{w['id']}/verification").json()["history"]]
    assert "info_requested" in kinds and "info_provided" in kinds and "verified" in kinds
    # provide-info with nothing open is a conflict
    assert co.post(f"/api/work-orders/{w['id']}/provide-info", {"note": "again again"}).status_code == 409


def test_reject_returns_to_in_progress_and_can_complete_again(client):
    o, ids = setup(client)
    r, w = completed_wo(o, ids)
    assert o.post(f"/api/work-orders/{w['id']}/verify", {"decision": "reject", "note": "x"}).status_code == 422
    v = o.ok("post", f"/api/work-orders/{w['id']}/verify", {"decision": "reject", "note": "Still dripping from the joint"})
    assert v["status"] == "in_progress" and v["completed_at"] is None
    assert o.get("/api/verification/queue").json()["counts"]["awaiting"] == 0
    o.ok("post", f"/api/work-orders/{w['id']}/status", {"status": "completed", "completion_notes": LONG + " Joint resealed."})
    assert o.get("/api/verification/queue").json()["counts"]["awaiting"] == 1


def test_reopen_verified_work(client):
    o, ids = setup(client)
    r, w = completed_wo(o, ids)
    assert o.post(f"/api/work-orders/{w['id']}/reopen", {"reason": "not verified yet at all"}).status_code == 409
    o.ok("post", f"/api/work-orders/{w['id']}/verify", {"decision": "approve", "note": "fine"})
    assert o.post(f"/api/work-orders/{w['id']}/reopen", {"reason": "short"}).status_code == 422
    d = o.ok("post", f"/api/work-orders/{w['id']}/reopen", {"reason": "Leak returned two days later"})
    assert d["work_order"]["status"] == "in_progress" and d["work_order"]["reopen_count"] == 1
    assert d["work_order"]["verified_at"] is None
    assert o.get(f"/api/requests/{r['id']}").json()["status"] == "in_progress"
    kinds = [e["kind"] for e in d["history"]]
    assert "verified" in kinds and "reopened" in kinds  # earlier verification is kept in history
    assert "workorder.reopened" in [a["action"] for a in o.get("/api/org/activity").json()["items"]]
    # the reopened job can be completed and verified again
    o.ok("post", f"/api/work-orders/{w['id']}/status", {"status": "completed", "completion_notes": LONG})
    assert o.ok("post", f"/api/work-orders/{w['id']}/verify", {"decision": "approve"})["status"] == "verified"


def test_completion_report_validation_and_effect(client):
    o, ids = setup(client)
    r = approved_request(o, ids)
    w = o.ok("post", f"/api/requests/{r['id']}/work-orders", {"instructions": "Fix"})
    assert report(o, w["id"]).status_code == 409  # not started yet
    o.ok("post", f"/api/work-orders/{w['id']}/assign", {"vendor_id": ids["vendor"], "estimated_cost_cents": 100})
    o.ok("post", f"/api/work-orders/{w['id']}/status", {"status": "in_progress"})
    assert report(o, w["id"], work_performed="short").status_code == 422
    assert report(o, w["id"], issue_resolved="maybe").status_code == 422
    assert report(o, w["id"], performed_by="").status_code == 422
    assert report(o, w["id"], labor_hours=-1).status_code == 422
    res = report(o, w["id"], parts_used="P-trap", labor_hours=1.5, follow_up_needed=True, follow_up_notes="Check again in a week")
    assert res.status_code == 200
    d = res.json()
    assert d["work_order"]["completion_report"]["performed_by"] == "Sam from Aqua Pros"
    met = {c["key"]: c["met"] for c in d["checks"]["items"]}
    assert met["report"] is True
    assert any("follow-up" in f for f in d["checks"]["flags"])
    staff = add_member(o, "staff")
    assert staff.post(f"/api/work-orders/{w['id']}/completion-report", {"performed_by": "x y", "work_performed": "long enough text", "issue_resolved": "yes"}).status_code == 403
    assert staff.get(f"/api/work-orders/{w['id']}/verification").status_code == 200
    assert staff.get("/api/verification/queue").status_code == 403


def test_queue_filters_and_pagination(client):
    o, ids = setup(client)
    for i in range(3):
        completed_wo(o, ids, title=f"Leak number {i}")
    q = o.get("/api/verification/queue?page_size=2").json()
    assert q["total"] == 3 and len(q["items"]) == 2
    assert o.get(f"/api/verification/queue?vendor_id={ids['vendor'] + 99}").json()["total"] == 0
    assert o.get(f"/api/verification/queue?property_id={ids['property']}").json()["total"] == 3
    o.ok("post", f"/api/work-orders/{q['items'][0]['id']}/verify", {"decision": "approve"})
    assert o.get("/api/verification/queue?view=recent").json()["total"] == 1


def test_verification_respects_organization_and_property_scope(client):
    o, ids = setup(client)
    r, w = completed_wo(o, ids)
    other = signup(client, "Org B", "owner@orgb.example.com", "Bea Owner")
    for m, path, body in (("get", f"/api/work-orders/{w['id']}/verification", None),
                          ("post", f"/api/work-orders/{w['id']}/verify", {"decision": "approve"}),
                          ("post", f"/api/work-orders/{w['id']}/reopen", {"reason": "long enough reason"}),
                          ("post", f"/api/work-orders/{w['id']}/provide-info", {"note": "long enough"})):
        res = getattr(other, m)(path, json=body) if body else getattr(other, m)(path)
        assert res.status_code == 404, path
    assert other.get("/api/verification/queue").json()["total"] == 0
    # property-restricted manager limited to another property
    p2 = o.ok("post", "/api/properties", {"name": "Elm Court", "address_line1": "2 Elm", "city": "Austin", "region": "tx", "postal_code": "78701"})
    pm = add_member(o, "property_manager", property_ids=[p2["id"]])
    assert pm.get("/api/verification/queue").json()["total"] == 0
    assert pm.get(f"/api/work-orders/{w['id']}/verification").status_code == 404
    assert pm.post(f"/api/work-orders/{w['id']}/verify", {"decision": "approve"}).status_code == 404
