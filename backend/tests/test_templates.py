def _p(c):
    c.post("/profiles", json={"username": "burhan", "display_name": "B"})


def test_template_crud(client, other_user_client):
    _p(client)
    body = {"name": "Push day", "payload": {"muscles": ["chest", "shoulders"], "sets": [
        {"exercise": "Bench", "reps": 8, "weight": 135}]}}
    t = client.post("/templates", json=body).json()
    assert t["name"] == "Push day"
    assert client.get("/templates").json()[0]["payload"]["muscles"] == ["chest", "shoulders"]
    assert other_user_client.get("/templates").json() == []
    assert other_user_client.delete(f"/templates/{t['id']}").status_code == 403
    assert client.delete(f"/templates/{t['id']}").status_code == 204
    assert client.get("/templates").json() == []


def test_template_rejects_bad_muscle(client):
    _p(client)
    r = client.post("/templates", json={"name": "x", "payload": {"muscles": ["neck"]}})
    assert r.status_code == 422
