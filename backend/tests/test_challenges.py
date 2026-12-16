START, END = "2026-12-14", "2026-12-20"


def _two(client, other):
    client.post("/profiles", json={"username": "burhan", "display_name": "Burhan"})
    other.post("/profiles", json={"username": "friend", "display_name": "Friend"})


def _make(client, metric="workouts", invite=("friend",)):
    return client.post("/challenges?today=2026-12-16", json={
        "title": "Week 1", "metric": metric, "start_date": START, "end_date": END,
        "invite_usernames": list(invite)}).json()


def test_create_invite_join_and_standings(client, other_user_client):
    _two(client, other_user_client)
    c = _make(client)
    assert c["state"] == "active" and c["my_status"] == "joined"

    # invited user sees it, but isn't in the standings until they join
    mine = other_user_client.get("/challenges?today=2026-12-16").json()
    assert mine[0]["my_status"] == "invited"
    assert other_user_client.post(f"/challenges/{c['id']}/join").status_code == 204

    for _ in range(2):
        client.post("/workouts", json={"muscles": ["chest"], "logged_on": "2026-12-15"})
    other_user_client.post("/workouts", json={"muscles": ["abs"], "logged_on": "2026-12-16"})
    client.post("/workouts", json={"muscles": ["abs"], "logged_on": "2026-12-01"})  # outside the range

    d = client.get(f"/challenges/{c['id']}?today=2026-12-16").json()
    assert [(s["username"], s["value"], s["rank"]) for s in d["standings"]] == [("burhan", 2, 1), ("friend", 1, 2)]
    assert d["winners"] == []  # still running


def test_winner_after_end_and_ties_share_rank(client, other_user_client):
    _two(client, other_user_client)
    c = _make(client)
    other_user_client.post(f"/challenges/{c['id']}/join")
    client.post("/workouts", json={"muscles": ["chest"], "logged_on": "2026-12-15"})
    other_user_client.post("/workouts", json={"muscles": ["chest"], "logged_on": "2026-12-15"})
    d = client.get(f"/challenges/{c['id']}?today=2026-12-22").json()
    assert d["state"] == "ended"
    assert {w["username"] for w in d["winners"]} == {"burhan", "friend"}
    assert all(s["rank"] == 1 for s in d["standings"])


def test_volume_minutes_calories_metrics(client, other_user_client):
    _two(client, other_user_client)
    v = _make(client, "volume")
    client.post("/workouts", json={"muscles": ["chest"], "logged_on": "2026-12-15",
                                   "sets": [{"exercise": "Bench", "reps": 10, "weight": 100}]})
    assert client.get(f"/challenges/{v['id']}").json()["standings"][0]["value"] == 1000
    m = _make(client, "calories", invite=())
    client.post("/workouts", json={"is_cardio": True, "calories": 400, "logged_on": "2026-12-15"})
    assert client.get(f"/challenges/{m['id']}").json()["standings"][0]["value"] == 400


def test_non_members_cannot_view_or_join(client, other_user_client):
    _two(client, other_user_client)
    c = _make(client, invite=())
    assert other_user_client.get(f"/challenges/{c['id']}").status_code == 403
    assert other_user_client.post(f"/challenges/{c['id']}/join").status_code == 403


def test_validation_and_delete(client, other_user_client):
    _two(client, other_user_client)
    bad = client.post("/challenges", json={"title": "x", "metric": "steps", "start_date": START, "end_date": END})
    assert bad.status_code == 422
    bad = client.post("/challenges", json={"title": "x", "metric": "workouts", "start_date": END, "end_date": START})
    assert bad.status_code == 422
    c = _make(client)
    assert other_user_client.delete(f"/challenges/{c['id']}").status_code == 403
    assert client.delete(f"/challenges/{c['id']}").status_code == 204
    assert client.get("/challenges").json() == []


def test_leave(client, other_user_client):
    _two(client, other_user_client)
    c = _make(client)
    other_user_client.post(f"/challenges/{c['id']}/join")
    assert other_user_client.post(f"/challenges/{c['id']}/leave").status_code == 204
    assert other_user_client.get("/challenges").json() == []
    assert client.post(f"/challenges/{c['id']}/leave").status_code == 400


def test_passing_someone_sends_a_push(client, other_user_client, monkeypatch):
    sent = []
    monkeypatch.setattr("app.routers.workouts.notify", lambda ids, title, body, url="/": sent.append((ids, title, body)))
    _two(client, other_user_client)
    c = _make(client)
    other_user_client.post(f"/challenges/{c['id']}/join")

    other_user_client.post("/workouts", json={"muscles": ["abs"], "logged_on": "2026-12-15"})  # friend leads 1-0
    assert sent == []
    client.post("/workouts", json={"muscles": ["abs"], "logged_on": "2026-12-15"})  # tie, not a pass
    assert sent == []
    client.post("/workouts", json={"muscles": ["abs"], "logged_on": "2026-12-16"})  # burhan passes friend 2-1
    assert len(sent) == 1
    ids, title, body = sent[0]
    assert ids == ["22222222-2222-2222-2222-222222222222"]
    assert "Burhan" in body and "Week 1" in body
