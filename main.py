"""Command-line entry point for the substitute management system."""

from __future__ import annotations

import argparse
from pathlib import Path

from core.scheduler import SubstituteScheduler
from core.timetable_manager import TimetableManager
from parser.excel_parser import ExcelParser
from parser.pdf_parser import PDFTimetableParser
from sample_data.dummy_data import TEACHER_SUBJECTS, TIMETABLES
from utils.helpers import SCHOOL_DAYS, day_name_from_date, export_assignments_csv, is_school_day, parse_date, pretty_print_assignments


def build_scheduler(pdf_path: str | None, excel_path: str | None) -> SubstituteScheduler:
    if not pdf_path and not excel_path:
        return SubstituteScheduler(TimetableManager(TIMETABLES), TEACHER_SUBJECTS)

    if not pdf_path or not excel_path:
        raise ValueError("Both --pdf and --excel are required when using real school data.")

    teacher_subjects = ExcelParser(excel_path).parse()
    timetables = PDFTimetableParser(pdf_path, known_teachers=teacher_subjects.keys()).parse()
    return SubstituteScheduler(TimetableManager(timetables), teacher_subjects)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="School substitute arrangement management system")
    parser.add_argument("--pdf", help="Path to teacher timetable PDF")
    parser.add_argument("--excel", help="Path to teacher-subject Excel workbook")
    parser.add_argument("--absent", nargs="+", default=["Teacher A"], help="Absent teacher name(s)")
    parser.add_argument("--day", action="append", help="Restrict assignment to a day. Can be repeated.")
    parser.add_argument("--date", help="Absence date in YYYY-MM-DD format. Saturday/Sunday are blocked.")
    parser.add_argument("--csv", help="Optional CSV export path")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    scheduler = build_scheduler(args.pdf, args.excel)
    days = resolve_days(args.day, args.date)
    assignments = scheduler.assign_substitutes(args.absent, days=days)

    print(pretty_print_assignments(assignments))
    if args.csv:
        output = export_assignments_csv(assignments, Path(args.csv))
        print(f"\nCSV exported to: {output}")


def resolve_days(day_args: list[str] | None, date_arg: str | None) -> list[str] | None:
    if date_arg:
        day = day_name_from_date(parse_date(date_arg))
        if not is_school_day(day):
            raise ValueError(f"{day} is closed. School remains closed on Saturday and Sunday.")
        return [day]

    if not day_args:
        return None

    invalid = [day for day in day_args if day not in SCHOOL_DAYS]
    if invalid:
        raise ValueError(
            f"Invalid/closed day(s): {', '.join(invalid)}. Use only: {', '.join(SCHOOL_DAYS)}."
        )
    return day_args


if __name__ == "__main__":
    main()
