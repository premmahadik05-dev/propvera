from conftest import signup, world, new_request


def test_health_ready_and_create_request(client):
    assert client.get("/api/health").json()["ok"] is True
    assert client.get("/api/ready").json()["database"] is True
    o = signup(client)
    ids = world(o)
    r = new_request(o, ids)
    assert r["status"] == "new" and r["property_name"] == "Oak Plaza"
