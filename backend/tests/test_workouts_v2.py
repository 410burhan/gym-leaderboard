def _profile(c, name="burhan"):
    c.post("/profiles", json={"username": name, "display_name": name.title()})


def test_muscles_log_and_label(client):
    _profile(client)
    r = client.post("/workouts", json={"muscles": ["chest", "triceps"], "notes": "push"})
    assert r.status_code == 201
    body = r.json()
    assert body["muscles"] == ["chest", "triceps"]
    assert body["body_part"] == "chest, triceps"
    assert body["is_cardio"] is False


def test_must_pick_something(client):
    _profile(client)
    assert client.post("/workouts", json={}).status_code == 422
    assert client.post("/workouts", json={"muscles": []}).status_code == 422


def test_unknown_muscle_rejected(client):
    _profile(client)
    assert client.post("/workouts", json={"muscles": ["neck"]}).status_code == 422


def test_cardio_needs_minutes_or_calories(client):
    _profile(client)
    assert client.post("/workouts", json={"is_cardio": True}).status_code == 422
    r = client.post("/workouts", json={"is_cardio": True, "calories": 300})
    assert r.status_code == 201
    assert r.json()["body_part"] == "cardio"
    assert r.json()["calories"] == 300
    r = client.post("/workouts", json={"muscles": ["quads"], "is_cardio": True, "duration_minutes": 20})
    assert r.json()["body_part"] == "quads + cardio"


def test_duration_ignored_without_cardio(client):
    _profile(client)
    r = client.post("/workouts", json={"muscles": ["abs"], "duration_minutes": 45, "calories": 100})
    assert r.json()["duration_minutes"] is None
    assert r.json()["calories"] is None


def test_media_saved(client):
    _profile(client)
    r = client.post("/workouts", json={
        "muscles": ["biceps"],
        "media": [{"url": "https://x.supabase.co/a.jpg", "type": "image"}],
    })
    assert r.json()["media"] == [{"url": "https://x.supabase.co/a.jpg", "type": "image"}]
    assert client.post("/workouts", json={"muscles": ["biceps"], "media": [{"url": "u", "type": "gif"}]}).status_code == 422


def test_sets_saved_and_numbered(client):
    _profile(client)
    r = client.post("/workouts", json={"muscles": ["chest"], "sets": [
        {"exercise": "Bench Press", "reps": 8, "weight": 135},
        {"exercise": "bench press", "reps": 6, "weight": 155},
        {"exercise": "Dips", "reps": 12},
    ]})
    sets = r.json()["sets"]
    assert len(sets) == 3
    bench = [s for s in sets if s["exercise"].lower() == "bench press"]
    assert sorted(s["set_number"] for s in bench) == [1, 2]


def test_first_time_exercise_is_not_a_pr_then_heavier_is(client):
    _profile(client)
    first = client.post("/workouts", json={"muscles": ["chest"], "sets": [
        {"exercise": "Bench Press", "reps": 5, "weight": 135}]}).json()
    assert first["pr_exercises"] == []

    second = client.post("/workouts", json={"muscles": ["chest"], "sets": [
        {"exercise": "bench press", "reps": 5, "weight": 145},
        {"exercise": "bench press", "reps": 5, "weight": 135},
    ]}).json()
    assert second["pr_exercises"] == ["Bench Press"] or second["pr_exercises"] == ["bench press"]
    flags = {s["weight"]: s["is_pr"] for s in second["sets"]}
    assert flags[145] is True and flags[135] is False

    third = client.post("/workouts", json={"muscles": ["chest"], "sets": [
        {"exercise": "Bench Press", "reps": 5, "weight": 140}]}).json()
    assert third["pr_exercises"] == []  # below the 145 best


def test_more_reps_at_same_weight_is_a_pr_and_bodyweight_uses_reps(client):
    _profile(client)
    client.post("/workouts", json={"muscles": ["lats"], "sets": [{"exercise": "Pull-up", "reps": 8}]})
    r = client.post("/workouts", json={"muscles": ["lats"], "sets": [{"exercise": "Pull-up", "reps": 10}]}).json()
    assert r["pr_exercises"] == ["Pull-up"]

    client.post("/workouts", json={"muscles": ["quads"], "sets": [{"exercise": "Squat", "reps": 5, "weight": 200}]})
    r = client.post("/workouts", json={"muscles": ["quads"], "sets": [{"exercise": "Squat", "reps": 8, "weight": 200}]}).json()
    assert r["pr_exercises"] == ["Squat"]


def test_prs_are_per_user(client, other_user_client):
    _profile(client)
    _profile(other_user_client, "friend")
    client.post("/workouts", json={"muscles": ["chest"], "sets": [{"exercise": "Bench", "reps": 5, "weight": 300}]})
    r = other_user_client.post("/workouts", json={"muscles": ["chest"], "sets": [{"exercise": "Bench", "reps": 5, "weight": 100}]}).json()
    assert r["pr_exercises"] == []


def test_last_workout(client):
    _profile(client)
    assert client.get("/workouts/last").status_code == 404
    client.post("/workouts", json={"muscles": ["chest"], "logged_on": "2026-01-01"})
    client.post("/workouts", json={"muscles": ["quads"], "logged_on": "2026-01-03"})
    client.post("/workouts", json={"body_part": "rest day", "logged_on": "2026-01-04"})
    assert client.get("/workouts/last").json()["muscles"] == ["quads"]


def test_delete_removes_sets_and_reactions(client, other_user_client):
    _profile(client)
    _profile(other_user_client, "friend")
    w = client.post("/workouts", json={"muscles": ["chest"], "sets": [{"exercise": "Bench", "reps": 5, "weight": 100}]}).json()
    other_user_client.put(f"/workouts/{w['id']}/reactions/fire")
    other_user_client.post(f"/workouts/{w['id']}/comments", json={"body": "nice"})
    assert client.delete(f"/workouts/{w['id']}").status_code == 204
    assert client.get(f"/workouts/{w['id']}").status_code == 404


def test_feed_and_profile_include_sets(client, other_user_client):
    _profile(client)
    _profile(other_user_client, "friend")
    client.post("/follows/burhan")  # no-op safety; real follow below
    other_user_client.post("/follows/burhan")
    client.post("/workouts", json={"muscles": ["chest"], "sets": [{"exercise": "Bench", "reps": 5, "weight": 100}]})
    feed = other_user_client.get("/feed").json()
    assert feed[0]["workout"]["sets"][0]["exercise"] == "Bench"
    prof = other_user_client.get("/profiles/burhan/workouts").json()
    assert prof[0]["sets"][0]["weight"] == 100
