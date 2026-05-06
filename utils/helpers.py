"""Shared normalization and rendering helpers."""

from __future__ import annotations

from collections.abc import Mapping
import csv
from datetime import date, datetime
from pathlib import Path
import re
from typing import Any

try:
    from tabulate import tabulate
except ImportError:  # pragma: no cover
    tabulate = None


SCHOOL_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
CLOSED_DAYS = ("Saturday", "Sunday")
DAYS = SCHOOL_DAYS
PERIODS_PER_DAY = 8


def normalize_name(value: str | None) -> str:
    """Normalize teacher names while preserving readable title casing."""
    if not value:
        return ""
    text = re.sub(r"\s+", " ", str(value).replace("\n", " ")).strip()
    text = text.replace("Ms.", "Ms. ").replace("Mr.", "Mr. ").replace("Dr.", "Dr. ")
    text = re.sub(r"\s+", " ", text)
    return text.upper()


def normalize_subject(value: str | None) -> str:
    """Normalize subjects for comparison."""
    if not value:
        return ""
    text = str(value).replace("\n", " ")
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(r"[^A-Za-z0-9&.+ ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def normalize_cell(value: Any) -> str:
    """Normalize a PDF table cell."""
    if value is None:
        return ""
    text = str(value).replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n+", " / ", text)
    return text.strip()


def cell_has_class(cell: str) -> bool:
    """Return True when a timetable cell represents an occupied teaching period."""
    text = normalize_cell(cell)
    if not text:
        return False
    return text.lower() not in {"free", "-", "--", "x", "na", "n/a", "nil"}


def day_name_from_date(value: date) -> str:
    """Return weekday name for a date."""
    return value.strftime("%A")


def parse_date(value: str) -> date:
    """Parse an ISO date string."""
    return datetime.strptime(value, "%Y-%m-%d").date()


def is_school_day(day: str) -> bool:
    """Return True for Monday-Friday working days."""
    return day in SCHOOL_DAYS


def subjects_match(required: str, candidate_subjects: list[str]) -> bool:
    """Fuzzy subject matching between timetable text and teacher subject list."""
    required_norm = normalize_subject(required)
    if not required_norm:
        return False
    tokens = set(required_norm.split())
    for subject in candidate_subjects:
        subject_norm = normalize_subject(subject)
        if not subject_norm:
            continue
        if subject_norm in required_norm or required_norm in subject_norm:
            return True
        if tokens and tokens.intersection(subject_norm.split()):
            return True
    return False


AssignmentKey = tuple[str, int] | tuple[str, str, int]


def pretty_print_assignments(assignments: Mapping[AssignmentKey, Mapping[str, Any]]) -> str:
    """Render assignments as a readable table."""
    rows = [
        [
            absent,
            day,
            period,
            item.get("subject", ""),
            item.get("assigned_to") or "UNASSIGNED",
            item.get("own_slot", ""),
            item.get("reason", ""),
        ]
        for absent, day, period, item in _sorted_assignment_rows(assignments)
    ]
    headers = ["Absent Teacher", "Day", "Period", "Subject/Class", "Assigned To", "Own Slot", "Reason"]
    if tabulate:
        return tabulate(rows, headers=headers, tablefmt="github")

    widths = [max(len(str(row[index])) for row in [headers, *rows]) for index in range(len(headers))]
    lines = [" | ".join(str(headers[i]).ljust(widths[i]) for i in range(len(headers)))]
    lines.append("-+-".join("-" * width for width in widths))
    lines.extend(" | ".join(str(row[i]).ljust(widths[i]) for i in range(len(headers))) for row in rows)
    return "\n".join(lines)


def export_assignments_csv(assignments: Mapping[AssignmentKey, Mapping[str, Any]], path: str | Path) -> Path:
    """Export assignments to CSV."""
    output = Path(path)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["absent_teacher", "day", "period", "subject", "assigned_to", "own_slot", "reason"])
        for absent, day, period, item in _sorted_assignment_rows(assignments):
            writer.writerow(
                [
                    absent,
                    day,
                    period,
                    item.get("subject", ""),
                    item.get("assigned_to", ""),
                    item.get("own_slot", ""),
                    item.get("reason", ""),
                ]
            )
    return output


def _sorted_assignment_rows(
    assignments: Mapping[AssignmentKey, Mapping[str, Any]],
) -> list[tuple[str, str, int, Mapping[str, Any]]]:
    rows = []
    for key, item in assignments.items():
        if len(key) == 2:
            day, period = key
            absent = str(item.get("absent_teacher", ""))
        else:
            absent, day, period = key
        rows.append((str(absent), str(day), int(period), item))
    return sorted(rows, key=lambda row: (_day_index(row[1]), row[0], row[2]))


def _day_index(day: str) -> int:
    return next((index for index, value in enumerate(DAYS) if day.startswith(value)), len(DAYS))
