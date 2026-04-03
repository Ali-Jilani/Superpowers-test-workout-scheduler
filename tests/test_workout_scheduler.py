# tests/test_workout_scheduler.py
import datetime
from workout_scheduler import parse_args, get_target_month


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
