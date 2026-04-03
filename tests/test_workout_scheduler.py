# tests/test_workout_scheduler.py
import datetime
import pytest
from workout_scheduler import parse_args, get_target_month, format_workout_description, validate_workouts, build_event_body


def test_parse_args_default_next_month():
    """With no args, target month should be next month."""
    args = parse_args([])
    today = datetime.date.today()
    if today.month == 12:
        expected = f"{today.year + 1}-01"
    else:
        expected = f"{today.year}-{today.month + 1:02d}"
    assert args.month == expected


def test_parse_args_explicit_month():
    """With --month flag, use that value."""
    args = parse_args(["--month", "2026-07"])
    assert args.month == "2026-07"


def test_get_target_month_returns_date_range():
    """get_target_month returns (first_day, last_day, num_days) for a month string."""
    first, last, num_days = get_target_month("2026-05")
    assert first == datetime.date(2026, 5, 1)
    assert last == datetime.date(2026, 5, 31)
    assert num_days == 31


def test_get_target_month_february():
    """February in a non-leap year."""
    first, last, num_days = get_target_month("2026-02")
    assert first == datetime.date(2026, 2, 1)
    assert last == datetime.date(2026, 2, 28)
    assert num_days == 28


def test_format_workout_description():
    workout = {
        "title": "HIIT Core Blast",
        "focus": "hiit_core",
        "duration_minutes": 15,
        "warm_up": "2 min light jogging in place, arm circles",
        "exercises": [
            {"name": "Burpees", "sets": 3, "reps": "10", "rest_seconds": 30},
            {"name": "Mountain Climbers", "sets": 3, "reps": "20", "rest_seconds": 20},
        ],
        "cool_down": "2 min deep breathing, child's pose",
        "description": "High-intensity core session.",
    }
    result = format_workout_description(workout)
    assert "Focus: hiit_core" in result
    assert "Duration: 15 minutes" in result
    assert "WARM-UP" in result
    assert "2 min light jogging in place, arm circles" in result
    assert "1. Burpees - 3 sets x 10 reps (30s rest)" in result
    assert "2. Mountain Climbers - 3 sets x 20 reps (20s rest)" in result
    assert "COOL-DOWN" in result
    assert "2 min deep breathing, child's pose" in result


def test_validate_workouts_valid():
    workouts = [
        {
            "date": "2026-05-01",
            "title": "HIIT Core Blast",
            "focus": "hiit_core",
            "duration_minutes": 15,
            "warm_up": "Jog in place",
            "exercises": [{"name": "Burpees", "sets": 3, "reps": "10", "rest_seconds": 30}],
            "cool_down": "Stretch",
            "description": "Core session.",
        }
    ]
    validate_workouts(workouts)  # should not raise


def test_validate_workouts_missing_field():
    workouts = [{"date": "2026-05-01", "title": "Test"}]  # missing fields
    with pytest.raises(ValueError, match="missing required fields"):
        validate_workouts(workouts)


def test_validate_workouts_not_a_list():
    with pytest.raises(ValueError, match="Expected a list"):
        validate_workouts({"date": "2026-05-01"})


def test_build_event_body():
    workout = {
        "date": "2026-05-01",
        "title": "HIIT Core Blast",
        "focus": "hiit_core",
        "duration_minutes": 15,
        "warm_up": "Jog in place",
        "exercises": [{"name": "Burpees", "sets": 3, "reps": "10", "rest_seconds": 30}],
        "cool_down": "Stretch",
        "description": "Core session.",
    }
    event = build_event_body(workout)
    assert event["summary"] == "Workout: HIIT Core Blast -SP"
    assert event["start"]["dateTime"] == "2026-05-01T17:15:00"
    assert event["end"]["dateTime"] == "2026-05-01T17:30:00"
    assert event["colorId"] == "2"
    assert "WARM-UP" in event["description"]
