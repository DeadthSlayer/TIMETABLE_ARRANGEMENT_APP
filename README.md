# TIMETABLE_ARRANGEMENT_APP
GIVE THE TIMETABLE OF TEACHERS AND THIER SUBJECT LIST , TELL WHO IS ABSENT(multiple) AND GET THE PERFECT ARRANGEMENTS IN NO TIME (1-5s)
# School Substitute Arrangement Management System

A locally hosted Python application for generating school substitute teacher arrangements from a teacher timetable PDF and a teacher-subject Excel file.

The app parses each teacher's timetable, accepts absent teacher names and an absence date, then assigns only teachers who are actually free in that exact day and period.

## Features

- Local Streamlit web app
- PDF timetable parser using visual table structure and selectable text
- Excel parser for teacher-subject mapping
- Absence date selection with automatic day detection
- Saturday and Sunday blocked because school remains closed
- Multiple absent teachers supported
- Strict no-clash substitute assignment
- Same-subject teacher preference
- Workload-aware assignment
- CSV export
- Parsed timetable preview for verification

## Scheduling Rules

The scheduler assigns substitutes using these hard rules:

- The substitute teacher must be free in their own timetable for the same day and period.
- The absent teacher cannot be assigned to themself.
- A teacher cannot be double-booked for the same period.
- A teacher should not exceed 7 periods in one day.
- Saturday and Sunday are not processed.

Candidates are ranked by:

1. Subject match
2. Lower daily workload
3. Fewer substitute assignments that day

## Supported Input Format

### Timetable PDF

The parser is adapted for a teacher-wise timetable PDF where:

- Each page contains two teacher timetables stacked vertically
- Each timetable has a heading like `Teacher DR ANITA SHUKLA`
- Rows are days such as `Mo`, `Tu`, `We`, `Th`, `Fr`
- Period columns are `1` to `8`
- `FRUIT BREAK` and `RECESS` columns are ignored
- Filled cells contain class/section text such as `XI B`, `X C`, `XII E`

### Excel File

The Excel parser expects teacher names and subjects. It supports the provided workbook layout:

- Header row contains `Name` and `sub`
- Teacher names are in the `Name` column
- Subjects are in the `sub` column
- Subjects can be separated by commas, slashes, semicolons, or pipes

Example:

| Name | sub |
|---|---|
| Dr. Anita Shukla | english |
| Mr. SK Gupta | physics |

## Project Structure

```text
.
├── core/
│   ├── scheduler.py
│   └── timetable_manager.py
├── parser/
│   ├── excel_parser.py
│   └── pdf_parser.py
├── sample_data/
│   └── dummy_data.py
├── tests/
│   └── test_scheduler.py
├── utils/
│   └── helpers.py
├── main.py
├── streamlit_app.py
├── requirements.txt
├── run_local.ps1
└── run_local.bat
```

## Requirements

- Python 3.10 or newer
- Windows, macOS, or Linux

Python packages are listed in `requirements.txt`.

## Setup

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

macOS/Linux:

```bash
source .venv/bin/activate
pip install -r requirements.txt
```

## Run Locally

### Windows PowerShell

```powershell
.\run_local.ps1
```

### Windows Command Prompt

```bat
run_local.bat
```

### Manual Streamlit Command

```bash
streamlit run streamlit_app.py
```

Open the app at:

```text
http://localhost:8501
```

## Using The Web App

1. Upload the timetable PDF.
2. Upload the teacher-subject Excel file.
3. Select the absence date.
4. Enter absent teacher names in the text box, one per line or comma-separated.
5. Confirm the matched absent teachers.
6. Click **Assign substitutes**.
7. Review the result table.
8. Download CSV if needed.

The result table includes `Own Timetable Slot`. Assigned teachers should show:

```text
FREE
```

That means the substitute does not clash with their own timetable.

## Command-Line Usage

```bash
python main.py --pdf "path/to/timetable.pdf" --excel "path/to/teachers.xlsx" --absent "DR ANITA SHUKLA" --date 2026-05-06 --csv arrangements.csv
```

Run with dummy data:

```bash
python main.py --absent "Teacher A"
```

Weekend dates are blocked:

```bash
python main.py --absent "Teacher A" --date 2026-05-09
```

## Testing

```bash
pytest
```

The tests cover:

- Basic substitute assignment
- No double-booking
- No clash with substitute teacher's own timetable
- Weekend blocking

## Troubleshooting

### No timetables were extracted from the PDF

- Confirm the PDF text is selectable.
- Confirm the timetable has visible table lines.
- Click **Refresh parsed data** in the sidebar.
- Restart the Streamlit app after code changes.

### Teacher name does not match

- Use the exact teacher name from the timetable or Excel file.
- Try entering only the main part of the name, for example `ANITA SHUKLA`.

### Substitute appears wrong

Check the `Own Timetable Slot` column. A valid substitute must show `FREE`.

## Notes

This project is designed for local school administration use. It does not upload files to any external server when run locally.
