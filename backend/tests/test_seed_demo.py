from datetime import date

import pytest

from app import models
from app.services.stats import user_stats
from scripts import seed_demo
from tests.conftest import TestingSessionLocal

TODAY = date(2026, 12, 18)  # a Friday


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(seed_demo, "IDS_FILE", tmp_path / "ids.json")
    s = TestingSessionLocal()
    s.add(models.Profile(id="me-1", username="burhan", display_name="Burhan"))
    s.commit()
    yield s
    s.close()


def test_seed_builds_a_streak_prs_and_social_data(db):
    result = seed_demo.seed(db, "burhan", today=TODAY)
    assert result["my_workouts"] == 7
    stats = user_stats(db, "me-1", TODAY)
    assert stats["day_streak"] == 7 and stats["worked_out_today"] is False
    assert stats["heat_7d"].get("chest", 0) >= 1 and stats["heat_7d"].get("quads", 0) >= 1
    assert db.query(models.ExerciseSet).filter_by(is_pr=True).count() > 0  # PRs are computed, not faked
    assert db.query(models.Profile).filter(models.Profile.username.like("demo_%")).count() == 4
    assert db.query(models.ChallengeMember).filter_by(user_id="me-1", status="invited").count() == 1
    assert db.query(models.CheckIn).count() == 1 and db.query(models.BuddyInvite).count() == 1
    assert result["bench_best"] is not None


def test_logging_one_heavier_set_afterwards_is_a_pr(db):
    from app.services.prs import build_sets
    from app import schemas
    seed_demo.seed(db, "burhan", today=TODAY)
    w, reps = max(
        db.query(models.ExerciseSet.weight, models.ExerciseSet.reps).filter_by(user_id="me-1", exercise_key="bench press").all()
    )
    rows = build_sets(db, "me-1", "x", [schemas.SetIn(exercise="Bench Press", reps=reps, weight=w + 5)])
    assert rows[0].is_pr is True


def test_seed_refuses_to_run_twice_and_reset_removes_only_demo_data(db):
    seed_demo.seed(db, "burhan", today=TODAY)
    with pytest.raises(SystemExit):
        seed_demo.seed(db, "burhan", today=TODAY)

    # something real that must survive a reset
    real = models.WorkoutLog(user_id="me-1", body_part="chest", muscles=["chest"], logged_on=date(2026, 12, 18))
    db.add(real)
    db.commit()
    real_id = real.id

    seed_demo.reset(db)
    assert db.query(models.Profile).filter(models.Profile.username.like("demo_%")).count() == 0
    assert db.query(models.Challenge).count() == 0
    assert db.query(models.Follow).count() == 0
    left = db.query(models.WorkoutLog).all()
    assert [w.id for w in left] == [real_id]
    assert db.query(models.ExerciseSet).count() == 0
    assert db.query(models.Profile).filter_by(username="burhan").count() == 1


def test_live_refresh_replaces_checkin_and_invite(db):
    seed_demo.seed(db, "burhan", today=TODAY)
    friends = {p.username: p for p in db.query(models.Profile).filter(models.Profile.username.like("demo_%"))}
    me = db.query(models.Profile).filter_by(username="burhan").first()
    seed_demo.refresh_live(db, friends, me)
    db.commit()
    assert db.query(models.CheckIn).count() == 1 and db.query(models.BuddyInvite).count() == 1


def test_missing_user_is_a_clear_error(db):
    with pytest.raises(SystemExit):
        seed_demo.seed(db, "nobody", today=TODAY)
