"""Workout Scheduler: generates personalized workouts via Claude API and schedules them in Google Calendar."""

import argparse
import calendar
import datetime
import json
import sys

# ── Configuration ──────────────────────────────────────────────

WORK_END_TIME = "17:00"
WORKOUT_START_OFFSET_MIN = 15
CALENDAR_ID = "primary"
CALENDAR_EVENT_COLOR = "2"
EVENT_TITLE_PREFIX = "Workout: "
EVENT_TITLE_SUFFIX = " -SP"

USER_PROFILE = {
    "age": 30,
    "sex": "male",
    "height_cm": 165,
    "weight_lbs": 150,
    "goals": ["lose 10 lbs of belly fat", "improve flexibility"],
    "equipment": "none",
    "workout_duration_min": 10,
    "workout_duration_max": 20,
}

WEEKLY_SPLIT = {
    0: "HIIT + Core",        # Monday
    1: "Flexibility + Mobility",  # Tuesday
    2: "HIIT + Core",        # Wednesday
    3: "Flexibility + Mobility",  # Thursday
    4: "HIIT + Core",        # Friday
    5: "Full-body Combo",    # Saturday
    6: "Active Recovery",    # Sunday
}


# ── CLI ────────────────────────────────────────────────────────

def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Schedule AI-generated workouts to Google Calendar.")
    today = datetime.date.today()
    if today.month == 12:
        default_month = f"{today.year + 1}-01"
    else:
        default_month = f"{today.year}-{today.month + 1:02d}"
    parser.add_argument("--month", default=default_month, help="Target month as YYYY-MM (default: next month)")
    return parser.parse_args(argv)


def get_target_month(month_str):
    year, month = map(int, month_str.split("-"))
    num_days = calendar.monthrange(year, month)[1]
    first = datetime.date(year, month, 1)
    last = datetime.date(year, month, num_days)
    return first, last, num_days


# ── Formatting ─────────────────────────────────────────────────

def format_workout_description(workout):
    exercises_lines = []
    for i, ex in enumerate(workout["exercises"], 1):
        exercises_lines.append(f"{i}. {ex['name']} - {ex['sets']} sets x {ex['reps']} reps ({ex['rest_seconds']}s rest)")

    return (
        f"Focus: {workout['focus']}\n"
        f"Duration: {workout['duration_minutes']} minutes\n"
        f"\n"
        f"WARM-UP\n"
        f"{workout['warm_up']}\n"
        f"\n"
        f"EXERCISES\n"
        + "\n".join(exercises_lines) + "\n"
        f"\n"
        f"COOL-DOWN\n"
        f"{workout['cool_down']}"
    )


# ── Validation ─────────────────────────────────────────────────

REQUIRED_WORKOUT_FIELDS = {"date", "title", "focus", "duration_minutes", "warm_up", "exercises", "cool_down", "description"}
REQUIRED_EXERCISE_FIELDS = {"name", "sets", "reps", "rest_seconds"}


def validate_workouts(workouts):
    if not isinstance(workouts, list):
        raise ValueError(f"Expected a list of workouts, got {type(workouts).__name__}")
    for i, w in enumerate(workouts):
        missing = REQUIRED_WORKOUT_FIELDS - set(w.keys())
        if missing:
            raise ValueError(f"Workout {i} missing required fields: {missing}")
        for j, ex in enumerate(w.get("exercises", [])):
            ex_missing = REQUIRED_EXERCISE_FIELDS - set(ex.keys())
            if ex_missing:
                raise ValueError(f"Workout {i}, exercise {j} missing required fields: {ex_missing}")
