"""Excel parser for teacher-subject mappings."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Iterable

import pandas as pd

from utils.helpers import normalize_name, normalize_subject


class ExcelParser:
    """Parse the school teacher-subject workbook.

    The supplied workbook uses:
    - row 2 as a title row: "Teaching Staff"
    - row 3 as headers: Sl.No., Name, sub
    - column B for teacher names
    - column C for subjects
    """

    NAME_ALIASES = {"teacher name", "name", "teacher", "staff name"}
    SUBJECT_ALIASES = {"subjects", "subject", "sub"}

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def parse(self) -> dict[str, list[str]]:
        """Return a mapping of normalized teacher name to normalized subjects."""
        frame = self._read_sheet()
        name_col = self._find_column(frame.columns, self.NAME_ALIASES)
        subject_col = self._find_column(frame.columns, self.SUBJECT_ALIASES)

        mapping: dict[str, list[str]] = {}
        for _, row in frame.iterrows():
            raw_name = row.get(name_col)
            if pd.isna(raw_name):
                continue

            name = normalize_name(str(raw_name))
            if not name or name.lower() in {"name", "teacher name"}:
                continue

            subjects = self._split_subjects(row.get(subject_col))
            mapping[name] = subjects

        return mapping

    def _read_sheet(self) -> pd.DataFrame:
        raw = pd.read_excel(self.path, sheet_name=0, header=None)
        header_index = self._detect_header_row(raw)
        frame = pd.read_excel(self.path, sheet_name=0, header=header_index)
        frame = frame.dropna(how="all")
        frame.columns = [str(col).strip() for col in frame.columns]
        return frame

    def _detect_header_row(self, raw: pd.DataFrame) -> int:
        for index, row in raw.iterrows():
            values = {str(value).strip().lower() for value in row.dropna().tolist()}
            if values & self.NAME_ALIASES and values & self.SUBJECT_ALIASES:
                return int(index)
        return 0

    @staticmethod
    def _find_column(columns: Iterable[object], aliases: set[str]) -> str:
        for column in columns:
            text = str(column).strip().lower()
            if text in aliases:
                return str(column)
        raise ValueError(f"Could not find required Excel column. Expected one of: {sorted(aliases)}")

    @staticmethod
    def _split_subjects(value: object) -> list[str]:
        if value is None or pd.isna(value):
            return []
        parts = re.split(r"[,/;|]+", str(value))
        return [subject for part in parts if (subject := normalize_subject(part))]
