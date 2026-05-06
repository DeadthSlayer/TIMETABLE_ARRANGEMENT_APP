"""Streamlit UI for substitute arrangement management."""

from __future__ import annotations

from difflib import get_close_matches
from pathlib import Path
import re
import tempfile

import pandas as pd
import streamlit as st

from core.scheduler import SubstituteScheduler
from core.timetable_manager import TimetableManager
from parser.excel_parser import ExcelParser
from parser.pdf_parser import PDFTimetableParser
from utils.helpers import SCHOOL_DAYS, day_name_from_date, export_assignments_csv, is_school_day, pretty_print_assignments


DEFAULT_PDF = Path(r"C:\Users\akhil\Downloads\TEACHERS TT 25-26(revised).pdf")
DEFAULT_EXCEL = Path(r"C:\Users\akhil\Downloads\teachers and subjects.xlsx")
DAYS = list(SCHOOL_DAYS)
PARSER_VERSION = "stacked-teacher-grid-v2"


st.set_page_config(page_title="Substitute Arrangement", layout="wide")
st.title("School Substitute Arrangement")

st.sidebar.header("Data Source")
use_local_files = st.sidebar.checkbox(
    "Use local school files",
    value=DEFAULT_PDF.exists() and DEFAULT_EXCEL.exists(),
    help="Loads the timetable PDF and teacher-subject Excel from Downloads.",
)
if st.sidebar.button("Refresh parsed data"):
    st.cache_data.clear()

pdf_file = None
excel_file = None
if not use_local_files:
    pdf_file = st.file_uploader("Upload teacher timetable PDF", type=["pdf"])
    excel_file = st.file_uploader("Upload teacher-subject Excel", type=["xlsx", "xls"])


def resolve_input_paths() -> tuple[Path | None, Path | None, tempfile.TemporaryDirectory | None]:
    if use_local_files:
        return DEFAULT_PDF, DEFAULT_EXCEL, None

    if not pdf_file or not excel_file:
        return None, None, None

    temp_dir = tempfile.TemporaryDirectory()
    tmp = Path(temp_dir.name)
    pdf_path = tmp / pdf_file.name
    excel_path = tmp / excel_file.name
    pdf_path.write_bytes(pdf_file.getvalue())
    excel_path.write_bytes(excel_file.getvalue())
    return pdf_path, excel_path, temp_dir


def teacher_key(name: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "", name.upper())


def parse_absent_text(raw_text: str, teachers: list[str]) -> tuple[list[str], list[str]]:
    teacher_by_key = {teacher_key(teacher): teacher for teacher in teachers}
    teacher_keys = list(teacher_by_key)
    matched: list[str] = []
    unmatched: list[str] = []

    for part in re.split(r"[\n,;]+", raw_text):
        typed = part.strip()
        if not typed:
            continue

        key = teacher_key(typed)
        if key in teacher_by_key:
            matched.append(teacher_by_key[key])
            continue

        close = get_close_matches(key, teacher_keys, n=1, cutoff=0.72)
        if close:
            matched.append(teacher_by_key[close[0]])
        else:
            unmatched.append(typed)

    return sorted(set(matched)), unmatched


@st.cache_data(show_spinner=False)
def load_school_data(
    pdf_path_text: str,
    excel_path_text: str,
    parser_version: str,
) -> tuple[dict[str, dict[str, list[str]]], dict[str, list[str]]]:
    _ = parser_version
    teacher_subjects = ExcelParser(excel_path_text).parse()
    timetables = PDFTimetableParser(pdf_path_text, known_teachers=teacher_subjects.keys()).parse()
    return timetables, teacher_subjects


pdf_path, excel_path, temp_dir = resolve_input_paths()

try:
    if pdf_path and excel_path:
        if not pdf_path.exists() or not excel_path.exists():
            st.error("The selected local PDF or Excel file was not found.")
            st.stop()

        with st.spinner("Parsing timetable and teacher-subject data..."):
            timetables, teacher_subjects = load_school_data(str(pdf_path), str(excel_path), PARSER_VERSION)

        if not timetables:
            st.warning(
                "No timetables were extracted from the PDF. Use Refresh parsed data after changing files, "
                "and confirm the PDF page has selectable teacher names plus a visible grid."
            )
            st.stop()

        teachers = sorted(timetables)
        occupied_cells = sum(1 for timetable in timetables.values() for periods in timetable.values() for cell in periods if cell)
        st.subheader("Absence Entry")
        absent_text = st.text_area(
            "Type absent teacher name(s)",
            placeholder="Example:\nMs. SADHNA TIWARI\nMr. SK GUPTA",
            height=100,
            help="Enter one teacher per line, or separate names with commas.",
        )
        typed_absent, unmatched_absent = parse_absent_text(absent_text, teachers)
        picked_absent = st.multiselect("Or select absent teacher(s)", teachers)
        absent = sorted(set(typed_absent + picked_absent))

        if unmatched_absent:
            st.warning("Could not match: " + ", ".join(unmatched_absent))
        if absent:
            st.success("Absent marked: " + ", ".join(absent))

        absence_date = st.date_input("Absence date")
        selected_day = day_name_from_date(absence_date)
        school_closed = not is_school_day(selected_day)
        if school_closed:
            st.error(f"{selected_day} is a school holiday. School remains closed on Saturday and Sunday.")
        else:
            st.info(f"Arrangement day: {selected_day}")

        process_all_days = st.checkbox("Process all working days", value=False)
        days = DAYS if process_all_days else [selected_day]

        col1, col2, col3, col4, col5 = st.columns(5)
        col1.metric("Teachers parsed", len(timetables))
        col2.metric("Subject mappings", len(teacher_subjects))
        col3.metric("Filled periods seen", occupied_cells)
        col4.metric("Selected absent", len(absent))
        col5.metric("Day", selected_day)

        with st.expander("Preview parsed timetable structure"):
            preview_teacher = st.selectbox("Teacher preview", teachers)
            preview = timetables.get(preview_teacher, {})
            st.dataframe(
                pd.DataFrame.from_dict(
                    preview,
                    orient="index",
                    columns=[f"P{i}" for i in range(1, 9)],
                ),
                use_container_width=True,
            )

        if st.button("Assign substitutes", type="primary", disabled=not absent or school_closed):
            scheduler = SubstituteScheduler(TimetableManager(timetables), teacher_subjects)
            assignments = scheduler.assign_substitutes(absent, days=days or None)
            rows = [
                {
                    "Absent Teacher": item.get("absent_teacher", key[0] if len(key) == 3 else ""),
                    "Absence Date": str(absence_date) if not process_all_days else "All working days",
                    "Day": key[1] if len(key) == 3 else key[0],
                    "Period": key[2] if len(key) == 3 else key[1],
                    "Subject/Class": item.get("subject", ""),
                    "Assigned To": item.get("assigned_to") or "UNASSIGNED",
                    "Own Timetable Slot": item.get("own_slot", ""),
                    "Reason": item.get("reason", ""),
                }
                for key, item in assignments.items()
            ]
            st.dataframe(rows, use_container_width=True, hide_index=True)
            st.code(pretty_print_assignments(assignments), language="text")

            with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as handle:
                csv_path = Path(handle.name)
            export_assignments_csv(assignments, csv_path)
            st.download_button(
                "Download CSV",
                data=csv_path.read_bytes(),
                file_name="substitute_assignments.csv",
                mime="text/csv",
            )
    else:
        st.info("Upload both files, or enable local school files in the sidebar.")
finally:
    if temp_dir is not None:
        temp_dir.cleanup()
