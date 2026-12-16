from datetime import date, timedelta

from app.services.stats import day_streaks, week_streak, week_start


def d(n):  # n days ago relative to a fixed "today"
    return TODAY - timedelta(days=n)


TODAY = date(2026, 12, 16)  # a Wednesday


def test_day_streak_counts_back_from_today():
    assert day_streaks({d(0), d(1), d(2)}, TODAY) == (3, 3)


def test_day_streak_alive_until_end_of_today():
    assert day_streaks({d(1), d(2)}, TODAY)[0] == 2


def test_day_streak_broken_after_missing_a_day():
    assert day_streaks({d(2), d(3)}, TODAY)[0] == 0


def test_best_streak_remembered():
    cur, best = day_streaks({d(0), d(10), d(11), d(12), d(13)}, TODAY)
    assert cur == 1 and best == 4


def test_no_workouts():
    assert day_streaks(set(), TODAY) == (0, 0)
    assert week_streak([], TODAY) == 0


def test_week_streak_needs_three_days_per_week():
    mon = week_start(TODAY)
    last_week = [mon - timedelta(days=7 - i) for i in range(3)]
    two_weeks = [mon - timedelta(days=14 - i) for i in range(3)]
    assert week_streak(last_week + two_weeks, TODAY) == 2
    # the current week counts once it hits the goal
    this_week = [mon, mon + timedelta(days=1), mon + timedelta(days=2)]
    assert week_streak(last_week + this_week, TODAY) == 2
    # a thin week in between breaks it
    thin = [mon - timedelta(days=7)]
    assert week_streak(thin + two_weeks, TODAY) == 0


def _p(c):
    c.post("/profiles", json={"username": "burhan", "display_name": "B"})


def test_stats_endpoint_streak_heatmap_and_charts(client):
    _p(client)
    for n, muscles in [(0, ["chest", "triceps"]), (1, ["chest"]), (2, ["quads"])]:
        client.post("/workouts", json={"muscles": muscles, "logged_on": d(n).isoformat(),
                                       "sets": [{"exercise": "Bench", "reps": 10, "weight": 100}]})
    client.post("/workouts", json={"is_cardio": True, "calories": 250, "duration_minutes": 30, "logged_on": d(0).isoformat()})
    s = client.get(f"/stats/me?today={TODAY.isoformat()}").json()
    assert s["day_streak"] == 3
    assert s["worked_out_today"] is True
    assert s["heat_7d"]["chest"] == 2
    assert s["heat_7d"]["quads"] == 1
    assert len(s["weekly"]) == 12
    this_week = s["weekly"][-1]
    assert this_week["calories"] == 250
    assert this_week["volume"] >= 1000
    assert this_week["workouts"] >= 2


def test_legacy_logs_feed_the_heatmap(client):
    _p(client)
    client.post("/workouts", json={"body_part": "legs", "logged_on": d(1).isoformat()})
    s = client.get(f"/stats/me?today={TODAY.isoformat()}").json()
    assert s["heat_7d"]["quads"] == 1 and s["heat_7d"]["glutes"] == 1


def test_rest_days_do_not_count_toward_streak(client):
    _p(client)
    client.post("/workouts", json={"body_part": "rest day", "logged_on": d(0).isoformat()})
    assert client.get(f"/stats/me?today={TODAY.isoformat()}").json()["day_streak"] == 0


def test_stats_for_other_user_and_404(client, other_user_client):
    _p(client)
    other_user_client.post("/profiles", json={"username": "friend", "display_name": "F"})
    client.post("/workouts", json={"muscles": ["abs"], "logged_on": d(0).isoformat()})
    assert other_user_client.get(f"/stats/burhan?today={TODAY.isoformat()}").json()["day_streak"] == 1
    assert client.get("/stats/nobody").status_code == 404
