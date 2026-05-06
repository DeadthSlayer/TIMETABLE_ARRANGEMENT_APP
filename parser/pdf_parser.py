"""PDF timetable parser tailored for the two-teacher-per-page timetable PDF."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Iterable

import pdfplumber

from utils.helpers import DAYS, normalize_cell, normalize_name


@dataclass(frozen=True)
class PdfParseConfig:
    """Configurable knobs for timetable extraction."""

    periods_per_day: int = 8
    top_crop_ratio: float = 0.04
    bottom_crop_ratio: float = 0.98
    middle_gap_points: float = 8.0
    line_cluster_tolerance: float = 4.0
    min_visual_columns: int = 9
    min_visual_rows: int = 6


class PDFTimetableParser:
    """Extract teacher timetables from a PDF with two timetable blocks per page."""

    TABLE_SETTINGS = {
        "vertical_strategy": "lines",
        "horizontal_strategy": "lines",
        "snap_tolerance": 5,
        "join_tolerance": 5,
        "intersection_tolerance": 6,
        "text_tolerance": 3,
    }

    FALLBACK_TABLE_SETTINGS = {
        "vertical_strategy": "text",
        "horizontal_strategy": "text",
        "snap_tolerance": 5,
        "join_tolerance": 5,
        "intersection_tolerance": 6,
        "text_tolerance": 3,
    }

    def __init__(
        self,
        path: str | Path,
        known_teachers: Iterable[str] | None = None,
        config: PdfParseConfig | None = None,
    ) -> None:
        self.path = Path(path)
        self.known_teachers = [normalize_name(name) for name in (known_teachers or [])]
        self._known_teacher_keys = {self._name_key(name): name for name in self.known_teachers}
        self.config = config or PdfParseConfig()

    def parse(self) -> dict[str, dict[str, list[str]]]:
        """Return timetable data keyed by teacher and day."""
        timetables: dict[str, dict[str, list[str]]] = {}

        with pdfplumber.open(self.path) as pdf:
            for page_number, page in enumerate(pdf.pages, start=1):
                page_timetables: dict[str, dict[str, list[str]]] = {}
                for half_index, crop in enumerate(self._teacher_crops(page), start=1):
                    text = crop.extract_text(x_tolerance=2, y_tolerance=3) or ""
                    teacher_name = self._detect_teacher_name(text)
                    if not teacher_name:
                        continue

                    table = self._extract_table(crop)
                    timetable = self._table_to_timetable(table)
                    if timetable:
                        page_timetables[teacher_name] = timetable

                if page_timetables:
                    timetables.update(page_timetables)
                    continue

                before_cell_scan = len(timetables)
                full_page_table = self._extract_table(page)
                self._merge_timetables(timetables, self._table_to_teacher_timetables_from_cells(full_page_table))
                if len(timetables) == before_cell_scan:
                    for crop in self._teacher_crops(page):
                        half_table = self._extract_table(crop)
                        self._merge_timetables(
                            timetables,
                            self._table_to_teacher_timetables_from_cells(half_table),
                        )

        return timetables

    def _merge_timetables(
        self,
        target: dict[str, dict[str, list[str]]],
        source: dict[str, dict[str, list[str]]],
    ) -> None:
        for teacher, timetable in source.items():
            if teacher not in target:
                target[teacher] = {day: [""] * self.config.periods_per_day for day in DAYS}
            for day, periods in timetable.items():
                if day not in target[teacher]:
                    target[teacher][day] = [""] * self.config.periods_per_day
                for index, cell in enumerate(periods[: self.config.periods_per_day]):
                    if cell and not target[teacher][day][index]:
                        target[teacher][day][index] = cell

    def _teacher_crops(self, page: pdfplumber.page.Page) -> list[pdfplumber.page.CroppedPage]:
        title_based_crops = self._teacher_crops_from_titles(page)
        if title_based_crops:
            return title_based_crops

        width = float(page.width)
        height = float(page.height)
        top = height * self.config.top_crop_ratio
        bottom = height * self.config.bottom_crop_ratio
        mid = (top + bottom) / 2
        gap = self.config.middle_gap_points / 2
        return [
            page.crop((0, top, width, mid - gap)),
            page.crop((0, mid + gap, width, bottom)),
        ]

    def _teacher_crops_from_titles(self, page: pdfplumber.page.Page) -> list[pdfplumber.page.CroppedPage]:
        words = page.extract_words(x_tolerance=2, y_tolerance=3, keep_blank_chars=False) or []
        title_tops = sorted(
            {
                float(word["top"])
                for word in words
                if word.get("text", "").strip().lower() == "teacher"
            }
        )
        if not title_tops:
            return []

        width = float(page.width)
        height = float(page.height)
        crops: list[pdfplumber.page.CroppedPage] = []
        for index, title_top in enumerate(title_tops):
            top = max(0.0, title_top - 18)
            bottom = title_tops[index + 1] - 8 if index + 1 < len(title_tops) else height * self.config.bottom_crop_ratio
            if bottom - top > 80:
                crops.append(page.crop((0, top, width, bottom)))
        return crops

    def _detect_teacher_name(self, text: str) -> str | None:
        title_text = normalize_name(" ".join(text.splitlines()[:6]))
        if self.known_teachers:
            text_key = self._name_key(title_text)
            matches = [name for key, name in self._known_teacher_keys.items() if key and key in text_key]
            if matches:
                return max(matches, key=len)

        for line in text.splitlines()[:8]:
            cleaned = normalize_name(re.sub(r"\b(time\s*table|teacher|period|day)\b", " ", line, flags=re.I))
            if not cleaned:
                continue
            if any(day.lower() in cleaned.lower().split() for day in DAYS):
                continue
            if re.search(r"\b(mr|ms|mrs|dr)\.?\b", cleaned, flags=re.I):
                return cleaned

        return None

    def _extract_table(self, crop: pdfplumber.page.CroppedPage) -> list[list[str]]:
        visual_table = self._extract_visual_grid_table(crop)
        if visual_table:
            return visual_table

        positioned_table = self._extract_positioned_word_table(crop)
        if positioned_table:
            return positioned_table

        table = crop.extract_table(self.TABLE_SETTINGS) or crop.extract_table(self.FALLBACK_TABLE_SETTINGS)
        if table:
            return [[normalize_cell(cell) for cell in row] for row in table if row]

        tables = crop.extract_tables(self.TABLE_SETTINGS) or crop.extract_tables(self.FALLBACK_TABLE_SETTINGS)
        if tables:
            largest = max(tables, key=lambda rows: len(rows) * max((len(row) for row in rows), default=0))
            return [[normalize_cell(cell) for cell in row] for row in largest if row]

        return []

    def _extract_visual_grid_table(self, crop: pdfplumber.page.CroppedPage) -> list[list[str]]:
        """Read the timetable by its drawn grid lines and cell boxes.

        This is more reliable for school timetable PDFs where text is selectable
        but table extraction misses the filled-cell structure.
        """
        edges = getattr(crop, "edges", [])
        if not edges:
            return []

        width = float(crop.width)
        height = float(crop.height)
        horizontal_positions: list[float] = []
        vertical_positions: list[float] = []

        for edge in edges:
            orientation = edge.get("orientation")
            x0 = float(edge.get("x0", 0))
            x1 = float(edge.get("x1", 0))
            top = float(edge.get("top", edge.get("y0", 0)))
            bottom = float(edge.get("bottom", edge.get("y1", top)))

            if orientation == "h" and abs(x1 - x0) >= width * 0.45:
                horizontal_positions.append(top)
            elif orientation == "v" and abs(bottom - top) >= height * 0.18:
                vertical_positions.append(x0)

        xs = self._cluster_positions(vertical_positions)
        ys = self._cluster_positions(horizontal_positions)
        if len(xs) < self.config.min_visual_columns or len(ys) < self.config.min_visual_rows:
            return []

        candidate = self._cells_from_grid(crop, xs, ys)
        if self._looks_like_timetable(candidate):
            return candidate

        # Some PDFs include extra page border lines. Try the densest inner grid.
        best: list[list[str]] = []
        for x_start in range(0, max(1, len(xs) - self.config.min_visual_columns + 1)):
            inner_xs = xs[x_start:]
            table = self._cells_from_grid(crop, inner_xs, ys)
            if self._looks_like_timetable(table) and self._table_score(table) > self._table_score(best):
                best = table
        return best

    def _cells_from_grid(
        self,
        crop: pdfplumber.page.CroppedPage,
        xs: list[float],
        ys: list[float],
    ) -> list[list[str]]:
        table: list[list[str]] = []
        for y0, y1 in zip(ys, ys[1:]):
            if y1 - y0 < 7:
                continue
            row: list[str] = []
            for x0, x1 in zip(xs, xs[1:]):
                if x1 - x0 < 8:
                    continue
                bbox = (x0 + 1, y0 + 1, x1 - 1, y1 - 1)
                try:
                    text = crop.within_bbox(bbox).extract_text(x_tolerance=2, y_tolerance=2) or ""
                except ValueError:
                    text = ""
                row.append(normalize_cell(text))
            if any(row):
                table.append(row)
        return table

    def _looks_like_timetable(self, table: list[list[str]]) -> bool:
        if len(table) < self.config.min_visual_rows:
            return False
        max_columns = max((len(row) for row in table), default=0)
        if max_columns < self.config.min_visual_columns:
            return False
        day_count = sum(1 for row in table if self._find_day_index(row) is not None)
        return day_count >= 3

    def _table_score(self, table: list[list[str]]) -> int:
        day_count = sum(1 for row in table if self._find_day_index(row) is not None)
        filled_cells = sum(1 for row in table for cell in row if cell)
        return day_count * 100 + filled_cells

    def _cluster_positions(self, positions: list[float]) -> list[float]:
        if not positions:
            return []
        clusters: list[list[float]] = []
        for position in sorted(positions):
            if not clusters or abs(position - clusters[-1][-1]) > self.config.line_cluster_tolerance:
                clusters.append([position])
            else:
                clusters[-1].append(position)
        return [sum(cluster) / len(cluster) for cluster in clusters]

    def _extract_positioned_word_table(self, crop: pdfplumber.page.CroppedPage) -> list[list[str]]:
        words = crop.extract_words(x_tolerance=2, y_tolerance=3, keep_blank_chars=False) or []
        if not words:
            return []

        rows = self._cluster_words_by_row(words)
        period_centers = self._period_centers_from_header(rows)
        if len(period_centers) < self.config.periods_per_day:
            period_centers = self._fallback_period_centers(crop, rows)

        table: list[list[str]] = []
        for row_words in rows:
            day_word = next((word for word in row_words if self._canonical_day(word.get("text", ""))), None)
            if not day_word:
                continue

            day = self._canonical_day(day_word.get("text", ""))
            period_cells: list[list[str]] = [[] for _ in range(self.config.periods_per_day)]
            for word in row_words:
                text = word.get("text", "")
                if word is day_word or self._canonical_day(text):
                    continue
                center = (float(word["x0"]) + float(word["x1"])) / 2
                period_index = min(range(len(period_centers)), key=lambda index: abs(period_centers[index] - center))
                if 0 <= period_index < self.config.periods_per_day:
                    period_cells[period_index].append(text)

            table.append([day] + [normalize_cell(" ".join(parts)) for parts in period_cells])

        return table if self._looks_like_timetable(table) else []

    def _cluster_words_by_row(self, words: list[dict]) -> list[list[dict]]:
        sorted_words = sorted(words, key=lambda word: (float(word["top"]), float(word["x0"])))
        rows: list[list[dict]] = []
        for word in sorted_words:
            top = float(word["top"])
            if not rows:
                rows.append([word])
                continue
            row_top = sum(float(item["top"]) for item in rows[-1]) / len(rows[-1])
            if abs(top - row_top) <= 5:
                rows[-1].append(word)
            else:
                rows.append([word])
        return [sorted(row, key=lambda word: float(word["x0"])) for row in rows]

    def _period_centers_from_header(self, rows: list[list[dict]]) -> list[float]:
        best: dict[int, float] = {}
        for row in rows:
            current: dict[int, float] = {}
            for word in row:
                text = word.get("text", "").strip()
                if re.fullmatch(r"[1-8]", text):
                    period = int(text)
                    current[period] = (float(word["x0"]) + float(word["x1"])) / 2
            if len(current) > len(best):
                best = current
        return [best[index] for index in range(1, self.config.periods_per_day + 1) if index in best]

    def _fallback_period_centers(self, crop: pdfplumber.page.CroppedPage, rows: list[list[dict]]) -> list[float]:
        day_right_edges = [
            float(word["x1"])
            for row in rows
            for word in row
            if self._canonical_day(word.get("text", ""))
        ]
        left = max(day_right_edges, default=float(crop.bbox[0]) + float(crop.width) * 0.15) + 4
        right = float(crop.bbox[2]) - 4
        width = max(1.0, right - left)
        cell_width = width / self.config.periods_per_day
        return [left + cell_width * (index + 0.5) for index in range(self.config.periods_per_day)]

    def _table_to_timetable(self, table: list[list[str]]) -> dict[str, list[str]]:
        timetable: dict[str, list[str]] = {}
        period_columns = self._period_column_indices(table)
        for row in table:
            cells = [normalize_cell(cell) for cell in row]
            if not any(cells):
                continue

            day_index = self._find_day_index(cells)
            if day_index is None:
                continue

            day = self._canonical_day(cells[day_index])
            if period_columns:
                period_cells = [cells[index] if index < len(cells) else "" for index in period_columns]
            else:
                period_cells = cells[day_index + 1 :]
            if len(period_cells) < self.config.periods_per_day:
                period_cells = period_cells + [""] * (self.config.periods_per_day - len(period_cells))
            timetable[day] = period_cells[: self.config.periods_per_day]

        return timetable

    def _period_column_indices(self, table: list[list[str]]) -> list[int]:
        best: dict[int, int] = {}
        for row in table[:5]:
            current: dict[int, int] = {}
            for index, cell in enumerate(row):
                text = normalize_cell(cell).strip()
                if re.fullmatch(r"[1-8]", text):
                    current[int(text)] = index
            if len(current) > len(best):
                best = current
        if len(best) < 5:
            return []
        return [best[period] for period in range(1, self.config.periods_per_day + 1) if period in best]

    def _table_to_teacher_timetables_from_cells(self, table: list[list[str]]) -> dict[str, dict[str, list[str]]]:
        """Build teacher schedules from a class/section timetable.

        Some school PDFs list classes/sections and put teacher names inside the
        occupied cells. This fallback uses the Excel teacher roster to find
        those names visually inside each timetable cell.
        """
        if not table or not self.known_teachers:
            return {}

        by_day_rows = self._teacher_timetables_from_day_rows(table)
        if by_day_rows:
            return by_day_rows
        return self._teacher_timetables_from_day_columns(table)

    def _teacher_timetables_from_day_rows(self, table: list[list[str]]) -> dict[str, dict[str, list[str]]]:
        result = self._empty_known_teacher_timetables()
        found = False

        for row in table:
            day_index = self._find_day_index(row)
            if day_index is None:
                continue
            day = self._canonical_day(row[day_index])
            period_cells = row[day_index + 1 : day_index + 1 + self.config.periods_per_day]
            for period_index, cell in enumerate(period_cells):
                for teacher in self._teachers_in_cell(cell):
                    result[teacher][day][period_index] = cell
                    found = True

        return self._prune_empty_timetables(result) if found else {}

    def _teacher_timetables_from_day_columns(self, table: list[list[str]]) -> dict[str, dict[str, list[str]]]:
        day_columns: dict[int, str] = {}
        for row in table[:4]:
            for index, cell in enumerate(row):
                day = self._canonical_day(cell)
                if day:
                    day_columns[index] = day

        if not day_columns:
            return {}

        result = self._empty_known_teacher_timetables()
        found = False
        period_number = 0

        for row in table:
            if any(self._canonical_day(cell) for cell in row):
                continue
            if not any(row):
                continue
            period_number += 1
            if period_number > self.config.periods_per_day:
                break
            for column_index, day in day_columns.items():
                if column_index >= len(row):
                    continue
                cell = row[column_index]
                for teacher in self._teachers_in_cell(cell):
                    result[teacher][day][period_number - 1] = cell
                    found = True

        return self._prune_empty_timetables(result) if found else {}

    def _empty_known_teacher_timetables(self) -> dict[str, dict[str, list[str]]]:
        return {
            teacher: {day: [""] * self.config.periods_per_day for day in DAYS}
            for teacher in self.known_teachers
        }

    def _prune_empty_timetables(
        self,
        timetables: dict[str, dict[str, list[str]]],
    ) -> dict[str, dict[str, list[str]]]:
        return {
            teacher: timetable
            for teacher, timetable in timetables.items()
            if any(cell for periods in timetable.values() for cell in periods)
        }

    def _teachers_in_cell(self, cell: str) -> list[str]:
        cell_key = self._name_key(cell)
        if not cell_key:
            return []

        matches: list[str] = []
        for teacher_key, teacher in self._known_teacher_keys.items():
            if teacher_key and teacher_key in cell_key:
                matches.append(teacher)
                continue

            surname = teacher_key[-6:]
            if len(surname) >= 4 and surname in cell_key:
                matches.append(teacher)

        return sorted(set(matches), key=len, reverse=True)

    @staticmethod
    def _find_day_index(cells: list[str]) -> int | None:
        for index, cell in enumerate(cells):
            if PDFTimetableParser._canonical_day(cell):
                return index
        return None

    @staticmethod
    def _canonical_day(value: str) -> str:
        token = re.sub(r"[^A-Za-z]", "", value).lower()
        aliases = {
            "m": "Monday",
            "mo": "Monday",
            "mon": "Monday",
            "monday": "Monday",
            "tu": "Tuesday",
            "t": "Tuesday",
            "tue": "Tuesday",
            "tues": "Tuesday",
            "tuesday": "Tuesday",
            "w": "Wednesday",
            "we": "Wednesday",
            "wed": "Wednesday",
            "wednesday": "Wednesday",
            "th": "Thursday",
            "thu": "Thursday",
            "thur": "Thursday",
            "thurs": "Thursday",
            "thursday": "Thursday",
            "f": "Friday",
            "fr": "Friday",
            "fri": "Friday",
            "friday": "Friday",
            "sa": "Saturday",
            "s": "Saturday",
            "sat": "Saturday",
            "saturday": "Saturday",
        }
        return aliases.get(token, "")

    @staticmethod
    def _name_key(value: str) -> str:
        return re.sub(r"[^A-Z0-9]+", "", normalize_name(value))
