from datetime import datetime, timedelta, timezone


def _two(client, other):
    client.post("/profiles", json={"username": "burhan", "display_name": "Burhan"})
    other.post("/profiles", json={"username": "friend", "display_name": "Friend"})


def test_checkin_visible_to_followers_only(client, other_user_client):
    _two(client, other_user_client)
    other_user_client.post("/follows/burhan")
    client.post("/checkins", json={"gym_name": "Life Time"})
    seen = other_user_client.get("/checkins/active").json()
    assert [(c["username"], c["gym_name"]) for c in seen] == [("burhan", "Life Time")]
    # burhan doesn't follow friend, but sees his own check-in
    assert [c["username"] for c in client.get("/checkins/active").json()] == ["burhan"]


def test_not_followed_means_not_visible(client, other_user_client):
    _two(client, other_user_client)
    client.post("/checkins", json={})
    assert other_user_client.get("/checkins/active").json() == []


def test_checkin_replaces_previous_and_checkout(client, other_user_client):
    _two(client, other_user_client)
    client.post("/checkins", json={"gym_name": "A"})
    client.post("/checkins", json={"gym_name": "B"})
    active = client.get("/checkins/active").json()
    assert len(active) == 1 and active[0]["gym_name"] == "B"
    assert client.delete("/checkins/active").status_code == 204
    assert client.get("/checkins/active").json() == []


def _in(hours):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


def test_buddy_invite_rsvp_flow(client, other_user_client):
    _two(client, other_user_client)
    other_user_client.post("/follows/burhan")
    inv = client.post("/buddies", json={"message": "Legs at 6, who's in?", "starts_at": _in(3)}).json()
    assert inv["is_mine"] is True and inv["going"] == []

    seen = other_user_client.get("/buddies").json()
    assert seen[0]["message"].startswith("Legs") and seen[0]["going_by_me"] is False
    assert other_user_client.post(f"/buddies/{inv['id']}/rsvp").status_code == 204
    other_user_client.post(f"/buddies/{inv['id']}/rsvp")  # idempotent
    after = client.get("/buddies").json()[0]
    assert [p["username"] for p in after["going"]] == ["friend"]
    other_user_client.delete(f"/buddies/{inv['id']}/rsvp")
    assert client.get("/buddies").json()[0]["going"] == []


def test_buddy_rules(client, other_user_client):
    _two(client, other_user_client)
    assert client.post("/buddies", json={"message": "x", "starts_at": _in(-5)}).status_code == 422
    inv = client.post("/buddies", json={"message": "x", "starts_at": _in(2)}).json()
    assert other_user_client.get("/buddies").json() == []  # not following
    assert other_user_client.delete(f"/buddies/{inv['id']}").status_code == 403
    assert client.delete(f"/buddies/{inv['id']}").status_code == 204
    assert client.get("/buddies").json() == []
