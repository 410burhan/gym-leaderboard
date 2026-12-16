def test_search_by_username(client, other_user_client):
    client.post("/profiles", json={"username": "burhan", "display_name": "Burhan Awan"})
    other_user_client.post("/profiles", json={"username": "friend123", "display_name": "Friend"})

    resp = client.get("/profiles/search?q=friend")
    assert resp.status_code == 200
    results = resp.json()
    assert len(results) == 1
    assert results[0]["username"] == "friend123"


def test_search_by_display_name(client, other_user_client):
    client.post("/profiles", json={"username": "burhan", "display_name": "Burhan Awan"})
    other_user_client.post("/profiles", json={"username": "someuser", "display_name": "Cool Lifter"})

    resp = client.get("/profiles/search?q=lifter")
    assert resp.status_code == 200
    assert resp.json()[0]["username"] == "someuser"


def test_search_excludes_self(client):
    client.post("/profiles", json={"username": "burhan", "display_name": "Burhan Awan"})
    resp = client.get("/profiles/search?q=burhan")
    assert resp.json() == []


def test_empty_query_returns_nothing(client, other_user_client):
    client.post("/profiles", json={"username": "burhan", "display_name": "Burhan"})
    other_user_client.post("/profiles", json={"username": "friend", "display_name": "Friend"})
    resp = client.get("/profiles/search?q=")
    assert resp.json() == []
