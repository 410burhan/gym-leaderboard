def _setup(client, other):
    client.post("/profiles", json={"username": "burhan", "display_name": "Burhan"})
    other.post("/profiles", json={"username": "friend", "display_name": "Friend"})
    return client.post("/workouts", json={"muscles": ["chest"]}).json()


def test_reactions_add_remove_counts(client, other_user_client):
    w = _setup(client, other_user_client)
    assert other_user_client.put(f"/workouts/{w['id']}/reactions/fire").status_code == 204
    assert other_user_client.put(f"/workouts/{w['id']}/reactions/fire").status_code == 204  # idempotent
    client.put(f"/workouts/{w['id']}/reactions/fire")
    other_user_client.put(f"/workouts/{w['id']}/reactions/clap")
    got = other_user_client.get(f"/workouts/{w['id']}").json()["workout"]
    assert got["reaction_counts"] == {"fire": 2, "clap": 1}
    assert sorted(got["my_reactions"]) == ["clap", "fire"]
    other_user_client.delete(f"/workouts/{w['id']}/reactions/fire")
    got = other_user_client.get(f"/workouts/{w['id']}").json()["workout"]
    assert got["reaction_counts"]["fire"] == 1 and got["my_reactions"] == ["clap"]


def test_bad_reaction_and_missing_workout(client, other_user_client):
    w = _setup(client, other_user_client)
    assert client.put(f"/workouts/{w['id']}/reactions/poop").status_code == 422
    assert client.put("/workouts/nope/reactions/fire").status_code == 404


def test_comments(client, other_user_client):
    w = _setup(client, other_user_client)
    c = other_user_client.post(f"/workouts/{w['id']}/comments", json={"body": "  beast  "}).json()
    assert c["body"] == "beast" and c["username"] == "friend"
    assert client.get(f"/workouts/{w['id']}/comments").json()[0]["body"] == "beast"
    assert client.get(f"/workouts/{w['id']}").json()["workout"]["comment_count"] == 1
    assert client.delete(f"/workout-comments/{c['id']}").status_code == 403
    assert other_user_client.delete(f"/workout-comments/{c['id']}").status_code == 204
    assert other_user_client.post(f"/workouts/{w['id']}/comments", json={"body": ""}).status_code == 422


def test_feed_shows_reactions(client, other_user_client):
    w = _setup(client, other_user_client)
    other_user_client.post("/follows/burhan")
    other_user_client.put(f"/workouts/{w['id']}/reactions/strong")
    e = other_user_client.get("/feed").json()[0]["workout"]
    assert e["reaction_counts"] == {"strong": 1} and e["my_reactions"] == ["strong"]
