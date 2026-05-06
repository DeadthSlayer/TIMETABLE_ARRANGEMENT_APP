from __future__ import annotations

from core.scheduler import SubstituteScheduler
from core.timetable_manager import TimetableManager
from main import resolve_days
from sample_data.dummy_data import TEACHER_SUBJECTS, TIMETABLES


def test_assign_substitutes_teacher_a() -> None:
    scheduler = SubstituteScheduler(TimetableManager(TIMETABLES), TEACHER_SUBJECTS)

    assignments = scheduler.assign_substitutes("Teacher A", days=["Monday"])

    assert assignments[("Monday", 1)]["assigned_to"] == "TEACHER B"
    assert assignments[("Monday", 3)]["assigned_to"] == "TEACHER C"


def test_no_double_booking_for_multiple_absent_teachers() -> None:
    timetables = {
        **TIMETABLES,
        "Teacher D": {
            "Monday": ["", "", "Math", "", "", "", "", ""],
            "Tuesday": ["", "", "", "", "", "", "", ""],
            "Wednesday": ["", "", "", "", "", "", "", ""],
            "Thursday": ["", "", "", "", "", "", "", ""],
            "Friday": ["", "", "", "", "", "", "", ""],
            "Saturday": ["", "", "", "", "", "", "", ""],
        },
    }
    subjects = {**TEACHER_SUBJECTS, "Teacher D": ["Math"]}
    scheduler = SubstituteScheduler(TimetableManager(timetables), subjects)

    assignments = scheduler.assign_substitutes(["Teacher A", "Teacher D"], days=["Monday"])
    period_three_assignments = [
        item["assigned_to"]
        for key, item in assignments.items()
        if len(key) == 3 and key[1] == "Monday" and key[2] == 3
    ]

    assert len(period_three_assignments) == len(set(period_three_assignments))


def test_substitute_must_be_free_in_same_period() -> None:
    timetables = {
        "Absent Teacher": {
            "Monday": ["Math", "", "", "", "", "", "", ""],
        },
        "Busy Same Period": {
            "Monday": ["Physics", "", "", "", "", "", "", ""],
        },
        "Free Same Period": {
            "Monday": ["", "Chemistry", "", "", "", "", "", ""],
        },
    }
    subjects = {
        "Absent Teacher": ["Math"],
        "Busy Same Period": ["Math"],
        "Free Same Period": ["Math"],
    }

    scheduler = SubstituteScheduler(TimetableManager(timetables), subjects)
    assignments = scheduler.assign_substitutes("Absent Teacher", days=["Monday"])

    assert assignments[("Monday", 1)]["assigned_to"] == "FREE SAME PERIOD"
    assert assignments[("Monday", 1)]["own_slot"] == "FREE"


def test_weekend_date_is_blocked() -> None:
    try:
        resolve_days(None, "2026-05-09")
    except ValueError as exc:
        assert "Saturday is closed" in str(exc)
    else:
        raise AssertionError("Saturday should be blocked")
