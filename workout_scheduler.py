"""Workout Scheduler: generates personalized workouts via Claude API and schedules them in Google Calendar."""

import argparse
import calendar
import datetime
import json
import sys
import time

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


# ── Workout Generation (Claude API) ───────────────────────────

import anthropic


def _parse_json_response(raw):
    """Extract JSON from a Claude response, stripping markdown fences if present."""
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]  # remove first line (```json)
        if raw.endswith("```"):
            raw = raw[:-3].strip()
    return json.loads(raw)


def _generate_week(client, days):
    """Generate workouts for a batch of days (up to 7)."""
    day_lines = []
    for d, focus in days:
        day_lines.append(f"  - {d.isoformat()} ({d.strftime('%A')}): {focus}")
    day_plan_text = "\n".join(day_lines)

    prompt = f"""Generate personalized bodyweight workouts as a JSON array.

USER PROFILE:
- Age: {USER_PROFILE['age']}, Sex: {USER_PROFILE['sex']}
- Height: {USER_PROFILE['height_cm']} cm, Weight: {USER_PROFILE['weight_lbs']} lbs
- Goals: {', '.join(USER_PROFILE['goals'])}
- Equipment: {USER_PROFILE['equipment']}
- Workout duration: {USER_PROFILE['workout_duration_min']}-{USER_PROFILE['workout_duration_max']} minutes per session

SCHEDULE ({len(days)} days):
{day_plan_text}

REQUIREMENTS:
- Each workout must follow its assigned focus for that day
- Each workout must include warm-up, 4-6 exercises, and cool-down
- HIIT + Core days: emphasize fat-burning and abdominal exercises (burpees, mountain climbers, plank variations, bicycle crunches, high knees, flutter kicks, etc.)
- Flexibility + Mobility days: dynamic stretching, yoga-inspired flows, hip openers, hamstring stretches, spinal twists
- Full-body Combo: mix of HIIT and flexibility
- Active Recovery: gentle stretching and yoga

Respond with ONLY a JSON array, no markdown, no other text:
[{{"date":"YYYY-MM-DD","title":"Short Title","focus":"hiit_core|flexibility_mobility|full_body_combo|active_recovery","duration_minutes":15,"warm_up":"warm-up description","exercises":[{{"name":"Exercise","sets":3,"reps":"10","rest_seconds":30}}],"cool_down":"cool-down description","description":"One sentence."}}]"""

    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=8000,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = message.content[0].text
    try:
        workouts = _parse_json_response(raw)
    except json.JSONDecodeError as e:
        print(f"ERROR: Claude returned invalid JSON.\n{e}\n\nRaw response:\n{raw[:500]}", file=sys.stderr)
        sys.exit(1)

    validate_workouts(workouts)
    return workouts


def generate_workouts(month_str, num_days):
    year, month = map(int, month_str.split("-"))

    # Build list of (date, focus) tuples
    all_days = []
    for day in range(1, num_days + 1):
        d = datetime.date(year, month, day)
        all_days.append((d, WEEKLY_SPLIT[d.weekday()]))

    # Split into weekly batches of 7
    client = anthropic.Anthropic()
    all_workouts = []
    for i in range(0, len(all_days), 7):
        batch = all_days[i:i + 7]
        week_num = (i // 7) + 1
        total_weeks = (len(all_days) + 6) // 7
        print(f"  Generating week {week_num}/{total_weeks}...")
        workouts = _generate_week(client, batch)
        all_workouts.extend(workouts)

    return all_workouts


# ── Google Calendar ────────────────────────────────────────────

import os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/calendar"]


def get_calendar_service():
    creds = None
    token_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "token.json")
    creds_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "credentials.json")

    if not os.path.exists(creds_path):
        print(
            "ERROR: credentials.json not found.\n\n"
            "Setup instructions:\n"
            "1. Go to https://console.cloud.google.com/\n"
            "2. Create a new project (or select existing)\n"
            "3. Enable the Google Calendar API\n"
            "4. Go to Credentials → Create Credentials → OAuth client ID\n"
            "5. Choose 'Desktop app' as application type\n"
            "6. Download the JSON and save it as 'credentials.json' in this directory",
            file=sys.stderr,
        )
        sys.exit(1)

    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(creds_path, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(token_path, "w") as f:
            f.write(creds.to_json())

    return build("calendar", "v3", credentials=creds)


def _get_iana_timezone():
    """Get the IANA timezone name (e.g. 'America/New_York') for the local system."""
    try:
        # Python 3.9+
        from zoneinfo import ZoneInfo
        import importlib.resources
    except ImportError:
        pass

    # Try tzlocal if available
    try:
        from tzlocal import get_localzone
        return str(get_localzone())
    except ImportError:
        pass

    # Try reading from Windows registry
    import winreg
    WINDOWS_TO_IANA = {
        "Eastern Standard Time": "America/New_York",
        "Central Standard Time": "America/Chicago",
        "Mountain Standard Time": "America/Denver",
        "Pacific Standard Time": "America/Los_Angeles",
        "Alaska Standard Time": "America/Anchorage",
        "Hawaiian Standard Time": "Pacific/Honolulu",
        "Atlantic Standard Time": "America/Halifax",
        "Newfoundland Standard Time": "America/St_Johns",
        "GMT Standard Time": "Europe/London",
        "W. Europe Standard Time": "Europe/Berlin",
        "Central European Standard Time": "Europe/Warsaw",
        "Romance Standard Time": "Europe/Paris",
        "AUS Eastern Standard Time": "Australia/Sydney",
        "Tokyo Standard Time": "Asia/Tokyo",
        "China Standard Time": "Asia/Shanghai",
        "India Standard Time": "Asia/Kolkata",
    }
    try:
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                             r"SYSTEM\CurrentControlSet\Control\TimeZoneInformation")
        win_tz = winreg.QueryValueEx(key, "TimeZoneKeyName")[0]
        winreg.CloseKey(key)
        if win_tz in WINDOWS_TO_IANA:
            return WINDOWS_TO_IANA[win_tz]
    except Exception:
        pass

    # Fallback
    return "America/New_York"


LOCAL_TIMEZONE = _get_iana_timezone()


def build_event_body(workout):
    date_str = workout["date"]
    hours, minutes = map(int, WORK_END_TIME.split(":"))
    start_hour = hours
    start_minute = minutes + WORKOUT_START_OFFSET_MIN
    if start_minute >= 60:
        start_hour += start_minute // 60
        start_minute = start_minute % 60

    start_time = f"{date_str}T{start_hour:02d}:{start_minute:02d}:00"

    end_dt = datetime.datetime.fromisoformat(start_time) + datetime.timedelta(minutes=workout["duration_minutes"])
    end_time = end_dt.strftime("%Y-%m-%dT%H:%M:%S")

    return {
        "summary": f"{EVENT_TITLE_PREFIX}{workout['title']}{EVENT_TITLE_SUFFIX}",
        "start": {"dateTime": start_time, "timeZone": LOCAL_TIMEZONE},
        "end": {"dateTime": end_time, "timeZone": LOCAL_TIMEZONE},
        "description": format_workout_description(workout),
        "colorId": CALENDAR_EVENT_COLOR,
    }


def get_existing_workout_dates(service, first_day, last_day):
    time_min = f"{first_day.isoformat()}T00:00:00"
    time_max = f"{last_day.isoformat()}T23:59:59"

    existing_dates = set()
    page_token = None
    while True:
        events_result = service.events().list(
            calendarId=CALENDAR_ID,
            timeMin=f"{time_min}+00:00" if "+" not in time_min else time_min,
            timeMax=f"{time_max}+00:00" if "+" not in time_max else time_max,
            singleEvents=True,
            orderBy="startTime",
            q=EVENT_TITLE_PREFIX,
            pageToken=page_token,
        ).execute()
        for event in events_result.get("items", []):
            summary = event.get("summary", "")
            if summary.startswith(EVENT_TITLE_PREFIX):
                start = event["start"].get("dateTime", event["start"].get("date", ""))
                date_part = start[:10]
                existing_dates.add(date_part)
        page_token = events_result.get("nextPageToken")
        if not page_token:
            break
    return existing_dates


def schedule_workouts(service, workouts):
    first_date = workouts[0]["date"]
    last_date = workouts[-1]["date"]
    first_day = datetime.date.fromisoformat(first_date)
    last_day = datetime.date.fromisoformat(last_date)

    print(f"Checking for existing workout events in {first_date} to {last_date}...")
    existing = get_existing_workout_dates(service, first_day, last_day)

    scheduled = 0
    skipped = 0
    failed = 0

    for workout in workouts:
        if workout["date"] in existing:
            skipped += 1
            continue
        event_body = build_event_body(workout)
        try:
            service.events().insert(calendarId=CALENDAR_ID, body=event_body).execute()
            scheduled += 1
            print(f"  Created: {event_body['summary']} on {workout['date']}")
            time.sleep(0.5)  # avoid Google Calendar rate limits
        except Exception as e:
            failed += 1
            print(f"  WARNING: Failed to create event for {workout['date']}: {e}", file=sys.stderr)

    print(f"\nScheduled {scheduled} workouts for {first_date[:7]} ({skipped} already existed, skipped)")
    if failed:
        print(f"  {failed} events failed to create — see warnings above.")


# ── Main ───────────────────────────────────────────────────────

def main():
    args = parse_args()
    month_str = args.month

    first, last, num_days = get_target_month(month_str)
    print(f"Generating {num_days} workouts for {month_str}...")

    workouts = generate_workouts(month_str, num_days)
    print(f"Generated {len(workouts)} workouts via Claude API.")

    service = get_calendar_service()
    schedule_workouts(service, workouts)


if __name__ == "__main__":
    main()
